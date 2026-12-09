"""Bluetooth identity worker: discovery, device-linked UserIDs and presence.

Three real radio paths, all started only on explicit request:

1. Discovery (``ble_scan``): a Classic Bluetooth inquiry through Windows (finds an
   iPhone while its Settings > Bluetooth screen is open, or any paired phone) plus a
   BLE advertisement scan. Each result carries the device's Bluetooth address.
2. Device-linked UserID: the coordinator links a discovered address to a learner. The
   address is the captured identifier; the coordinator derives the stable UserID from it.
3. Presence (coordinator context ``presence_watch``): registered Classic devices are
   paged with an uncached service query, so a paired iPhone answers while it is near
   even when it is locked. BLE addresses count as present when seen advertising.

Pairing (``bt_pair``): Windows pairs the chosen phone from inside DentaVerse; the iPhone shows
"Pair" with a six-digit code that DentaVerse also displays. A paired phone keeps a stable
address and answers presence pages, so it can act as the learner's key.

The original GATT path (``ble_connect``) still reads a UserID characteristic from a
peripheral advertising the DentaVerse service.
"""
import argparse
import asyncio
import logging
import re
import sys

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakBluetoothNotAvailableError, BleakBluetoothNotAvailableReason

from backend.workers.client import WorkerClient

SERVICE_UUID = "7d8f0001-9c7a-4b82-8f10-2da6d7e04a31"
USER_ID_UUID = "7d8f0002-9c7a-4b82-8f10-2da6d7e04a31"
ADDRESS = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")
PRESENCE_INTERVAL = 6.0
APPLE = 0x004C
APPLE_NEARBY_INFO = 0x10  # Continuity "Nearby Info": sent by an unlocked iPhone/iPad/Mac with Bluetooth on.
APPLE_NEAR_RSSI = -72  # Roughly within a couple of metres of the laptop.
RECENT_SECONDS = 90.0  # A phone seen by an earlier scan stays listed this long while discovery keeps running.
log = logging.getLogger("dentaverse.bluetooth")


def parse_user_id(data: bytes) -> str:
    if not 1 <= len(data) <= 64:
        raise ValueError("UserID must be 1–64 UTF-8 bytes")
    value = data.decode("utf-8", errors="strict").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("UserID must contain only letters, digits, hyphens or underscores")
    return value


def normalize_address(value) -> str | None:
    """Return AA:BB:CC:DD:EE:FF for a WinRT integer, a raw hex string or a colon form."""
    if isinstance(value, int) and 0 <= value < 1 << 48:
        raw = f"{value:012X}"
    elif isinstance(value, str):
        raw = re.sub(r"[^0-9A-Fa-f]", "", value).upper()
    else:
        return None
    if len(raw) != 12:
        return None
    address = ":".join(raw[i:i + 2] for i in range(0, 12, 2))
    return address if ADDRESS.match(address) and address != "00:00:00:00:00:00" else None


def clean_name(name) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", "", str(name or "")).strip()
    return text[:60]


def merge_devices(classic: list[dict], ble: list[dict], limit: int = 40) -> list[dict]:
    """One row per address; Classic names win, phones and GATT peripherals sort first."""
    merged: dict[str, dict] = {}
    for device in classic + ble:
        address = device["id"]
        existing = merged.get(address)
        if existing is None:
            merged[address] = dict(device)
            continue
        if not existing["name"] and device["name"]:
            existing["name"] = device["name"]
        existing["gatt"] = existing["gatt"] or device["gatt"]
        existing["paired"] = existing["paired"] or device["paired"]
        if device.get("rssi") is not None and (existing.get("rssi") is None or device["rssi"] > existing["rssi"]):
            existing["rssi"] = device["rssi"]
    # Unnamed BLE rows are anonymous beacons. A Classic device only answers an inquiry while it is
    # discoverable (an iPhone with Settings > Bluetooth open), so it keeps its row while its name resolves.
    rows = [d for d in merged.values() if d["name"] or d["gatt"] or d["category"] == "phone" or d["kind"] == "classic"]
    rows.sort(key=lambda d: (not d["gatt"], d["category"] != "phone", not d["paired"], -(d.get("rssi") or -127), d["name"].lower()))
    return rows[:limit]


def apple_nearby(manufacturer_data, rssi) -> bool:
    """True for an Apple "Nearby Info" advertisement close to the laptop.

    An iPhone sends these all the time but with a changing private address, so it cannot be a
    learner's key; it only tells the learner that their phone is here but not discoverable yet.
    """
    data = (manufacturer_data or {}).get(APPLE)
    return bool(data) and data[0] == APPLE_NEARBY_INFO and isinstance(rssi, int) and rssi >= APPLE_NEAR_RSSI


def remember(recent: dict, rows: list[dict], now: float) -> list[dict]:
    """Keep devices from recent scans so a phone that answered once stays listed while discovery runs.

    A device missing from the latest scan keeps its row without a signal, so it never counts as near.
    """
    current = {row["id"] for row in rows}
    for row in rows:
        recent[row["id"]] = (dict(row), now)
    for address, (row, seen) in list(recent.items()):
        if now - seen > RECENT_SECONDS:
            del recent[address]
    stale = [dict(row, rssi=None) for address, (row, _) in recent.items() if address not in current]
    return rows + stale


def category_for(major) -> str:
    # Bluetooth Class of Device major classes: 1 computer, 2 phone, 4 audio/video, 7 wearable.
    return {1: "computer", 2: "phone", 4: "audio", 7: "wearable"}.get(major if isinstance(major, int) else -1, "other")


def valid_rssi(value) -> int | None:
    # Windows reports 0 or -1 when it has no fresh reading for a device.
    return int(value) if isinstance(value, int) and not isinstance(value, bool) and -110 <= value <= -10 else None


def _winrt_value(properties, key):
    """Unbox a WinRT property value (strings, booleans and integers are all we read)."""
    import winrt.system as ws

    if not properties.has_key(key):
        return None
    boxed = properties.lookup(key)
    for unbox in (ws.unbox_string, ws.unbox_boolean, ws.unbox_int32, ws.unbox_uint32, ws.unbox_int16, ws.unbox_uint16,
                  ws.unbox_uint8, ws.unbox_int64, ws.unbox_uint64):
        try:
            return unbox(boxed)
        except Exception:  # Wrong type for this unboxer: try the next one.
            continue
    return None


CLASSIC_PROPS = ["System.Devices.Aep.DeviceAddress", "System.Devices.Aep.IsPaired", "System.Devices.Aep.SignalStrength",
                 "System.Devices.Aep.Bluetooth.Cod.Major", "System.ItemNameDisplay"]


def classic_row(name, properties, paired_hint) -> dict | None:
    address = normalize_address(_winrt_value(properties, CLASSIC_PROPS[0]))
    if not address:
        return None
    return {"id": address, "name": clean_name(name), "kind": "classic",
            "paired": bool(_winrt_value(properties, CLASSIC_PROPS[1])) or paired_hint,
            "rssi": valid_rssi(_winrt_value(properties, CLASSIC_PROPS[2])),
            "category": category_for(_winrt_value(properties, CLASSIC_PROPS[3])), "gatt": False}


async def classic_discover(seconds: float = 11.0, endpoints: dict | None = None) -> list[dict]:
    """Classic Bluetooth: an active inquiry for nearby devices plus phones paired with this PC (Windows).

    ``endpoints`` collects address -> Windows device id, which pairing needs later.
    """
    if sys.platform != "win32":
        return []
    from winrt.windows.devices.bluetooth import BluetoothDevice
    from winrt.windows.devices.enumeration import DeviceInformation, DeviceInformationKind

    kind = DeviceInformationKind.ASSOCIATION_ENDPOINT
    found: dict[str, dict] = {}
    paired = await DeviceInformation.find_all_async(BluetoothDevice.get_device_selector_from_pairing_state(True), CLASSIC_PROPS, kind)
    for info in paired:
        row = classic_row(info.name, info.properties, True)
        # Every device ever paired is listed by Windows; show phones and anything with a live signal.
        if row and (row["category"] == "phone" or row["rssi"] is not None):
            found[row["id"]] = row
            if endpoints is not None:
                endpoints[row["id"]] = info.id

    loop = asyncio.get_running_loop()
    nearby: dict[str, dict] = {}
    names: dict[str, tuple] = {}

    def added(_, info):
        row = classic_row(info.name, info.properties, False)
        if row:
            names[info.id] = row["id"]
            nearby[row["id"]] = row
            if endpoints is not None:
                endpoints[row["id"]] = info.id

    def updated(_, update):
        address = names.get(update.id)
        if address in nearby:
            rssi = valid_rssi(_winrt_value(update.properties, CLASSIC_PROPS[2]))
            if rssi is not None:
                nearby[address]["rssi"] = rssi
            # A phone often answers the inquiry first and sends its name and class a moment later.
            name = clean_name(_winrt_value(update.properties, CLASSIC_PROPS[4]))
            if name and not nearby[address]["name"]:
                nearby[address]["name"] = name
            category = category_for(_winrt_value(update.properties, CLASSIC_PROPS[3]))
            if category != "other":
                nearby[address]["category"] = category

    watcher = DeviceInformation.create_watcher(BluetoothDevice.get_device_selector_from_pairing_state(False), CLASSIC_PROPS, kind)
    watcher.add_added(lambda sender, info: loop.call_soon_threadsafe(added, sender, info))
    watcher.add_updated(lambda sender, update: loop.call_soon_threadsafe(updated, sender, update))
    watcher.start()
    try:
        await asyncio.sleep(seconds)
    finally:
        try:
            watcher.stop()
        except Exception:
            pass
    return list(found.values()) + [row for address, row in nearby.items() if address not in found]


async def ble_discover(seconds: float = 5.0) -> list[dict]:
    found = await BleakScanner.discover(timeout=seconds, return_adv=True)
    rows = []
    for address, (device, adv) in found.items():
        normalized = normalize_address(address)
        if not normalized:
            continue
        services = [s.lower() for s in (adv.service_uuids or [])]
        rssi = adv.rssi if isinstance(adv.rssi, int) else None
        rows.append({"id": normalized, "name": clean_name(adv.local_name or device.name), "kind": "ble", "paired": False,
                     "rssi": rssi, "category": "other", "gatt": SERVICE_UUID in services,
                     "apple": apple_nearby(adv.manufacturer_data, rssi)})
    return rows


PAIRING_FAILURES = {
    "AUTHENTICATION_TIMEOUT": "The phone did not confirm in time. Tap Pair on the phone when it asks.",
    "CONNECTION_REJECTED": "The phone declined. Tap Pair on the phone when it asks.",
    "AUTHENTICATION_FAILURE": "The codes did not match or the phone cancelled. Try again.",
    "PAIRING_CANCELED": "Pairing was cancelled on the phone. Try again.",
    "NOT_READY_TO_PAIR": "The phone is not ready. Keep Settings > Bluetooth open on it and try again.",
}


async def pair_device(endpoint_id: str, report) -> str:
    """Pair through Windows from inside DentaVerse; returns "paired" or raises ValueError with a reason.

    ``report(pin)`` is called when the phone shows its confirmation code. The PC side accepts the
    request; the learner confirms on the phone, which is what makes the phone their key.
    """
    if sys.platform != "win32":
        raise ValueError("In-app pairing needs Windows")
    from winrt.windows.devices.enumeration import DeviceInformation, DevicePairingKinds, DevicePairingResultStatus

    info = await DeviceInformation.create_from_id_async(endpoint_id)
    if info.pairing.is_paired:
        return "paired"
    if not info.pairing.can_pair:
        raise ValueError("Windows cannot pair this device. Keep Settings > Bluetooth open on the phone and discover again.")
    loop = asyncio.get_running_loop()

    def requested(_, args):
        pin = str(args.pin or "")
        loop.call_soon_threadsafe(report, pin if pin.isdigit() and 4 <= len(pin) <= 8 else None)
        args.accept()  # Accept on the PC; the learner confirms the same code on the phone.

    custom = info.pairing.custom
    token = custom.add_pairing_requested(requested)
    try:
        kinds = DevicePairingKinds.CONFIRM_ONLY | DevicePairingKinds.DISPLAY_PIN | DevicePairingKinds.CONFIRM_PIN_MATCH
        result = await asyncio.wait_for(custom.pair_async(kinds), 60)
    except asyncio.TimeoutError:
        raise ValueError(PAIRING_FAILURES["AUTHENTICATION_TIMEOUT"]) from None
    finally:
        custom.remove_pairing_requested(token)
    status = DevicePairingResultStatus(result.status)
    if status in (DevicePairingResultStatus.PAIRED, DevicePairingResultStatus.ALREADY_PAIRED):
        return "paired"
    reason = status.name.lower().replace("_", " ")
    raise ValueError(PAIRING_FAILURES.get(status.name, f"Pairing failed ({reason})."))


async def classic_present(address: str) -> bool:
    """Page a known Classic device with an uncached service query; True when it answers.

    Windows reports success with an empty service list when the page times out, so only a
    non-empty answer counts. iPhones expose RFCOMM services (hands-free, phonebook, messages).
    """
    if sys.platform != "win32":
        return False
    from winrt.windows.devices.bluetooth import BluetoothCacheMode, BluetoothDevice

    device = await BluetoothDevice.from_bluetooth_address_async(int(address.replace(":", ""), 16))
    if device is None:
        return False
    try:
        result = await asyncio.wait_for(device.get_rfcomm_services_async(BluetoothCacheMode.UNCACHED), 6)
        return int(result.error) == 0 and result.services.size > 0
    except (asyncio.TimeoutError, OSError):
        return False
    finally:
        try:
            device.close()
        except Exception:
            pass


async def presence_loop(transport: WorkerClient, radio: asyncio.Lock):
    """Report which linked devices are nearby while the coordinator asks for presence."""
    misses: dict[str, int] = {}
    while True:
        watch = transport.context.get("presence_watch") if transport.connected.is_set() else None
        if not isinstance(watch, list) or not watch:
            misses.clear()
            await asyncio.sleep(1.0)
            continue
        addresses = [a for a in (normalize_address(item) for item in watch[:8]) if a]
        present = []
        async with radio:
            try:
                seen_ble = {row["id"] for row in await ble_discover(3.0)}
            except Exception as exc:  # Radio errors are reported as absence, not crashes.
                log.info("BLE presence scan failed: %s", type(exc).__name__)
                seen_ble = set()
            try:
                live = {row["id"] for row in await classic_discover(0) if row["rssi"] is not None}
            except Exception as exc:
                log.info("Classic signal read failed: %s", type(exc).__name__)
                live = set()
            answers = {}
            for address in addresses:
                answered = address in seen_ble or address in live
                if not answered:
                    try:
                        answered = await classic_present(address)
                    except Exception as exc:
                        log.info("Classic presence check failed: %s", type(exc).__name__)
                answers[address] = answered
        for address, answered in answers.items():
            # Two consecutive misses before reporting absence; phones skip the odd page.
            misses[address] = 0 if answered else misses.get(address, 0) + 1
            if answered or misses[address] < 2:
                present.append(address)
        try:
            await transport.emit("BT_PRESENCE", {"watched": addresses, "present": present})
        except (OSError, ConnectionError):
            pass
        await asyncio.sleep(PRESENCE_INTERVAL)


def loop_time() -> float:
    return asyncio.get_running_loop().time()


def radio_error(exc: Exception) -> str:
    if isinstance(exc, BleakBluetoothNotAvailableError):
        if exc.reason == BleakBluetoothNotAvailableReason.POWERED_OFF:
            return "Bluetooth is off in Windows. Turn it on in Settings > Bluetooth & devices, then discover again."
        return str(exc.args[0]) if exc.args else "Bluetooth is not available on this computer."
    return str(exc) or type(exc).__name__


async def run(port: int):
    transport = WorkerClient("bluetooth", port)
    network = asyncio.create_task(transport.run())
    radio = asyncio.Lock()  # One scan or page at a time; Windows rejects overlapping radio work.
    pending: set[asyncio.Task] = set()
    presence = asyncio.create_task(presence_loop(transport, radio))
    devices: dict[str, dict] = {}
    endpoints: dict[str, str] = {}
    recent: dict[str, tuple] = {}
    peripheral = None
    try:
        while True:
            await transport.connected.wait()
            command = await transport.commands.get()
            if command.get("session_id") != transport.session_id:
                continue
            try:
                kind = command["command"]
                if kind == "shutdown":
                    return
                if kind == "ble_scan":
                    await transport.emit("BLE_STATUS", {"status": "scanning"})
                    # One radio job at a time: a BLE scan running during the Classic inquiry makes phones miss it.
                    async with radio:
                        try:
                            classic = await classic_discover(endpoints=endpoints)
                        except Exception as exc:
                            classic = exc
                        try:
                            ble = await ble_discover()
                        except Exception as exc:
                            ble = exc
                    errors = [r for r in (classic, ble) if isinstance(r, BaseException)]
                    ble_rows = [] if isinstance(ble, BaseException) else ble
                    iphone_hint = any(row.get("apple") for row in ble_rows)
                    fresh = merge_devices([] if isinstance(classic, BaseException) else classic,
                                          [{k: v for k, v in row.items() if k != "apple"} for row in ble_rows])
                    rows = merge_devices(remember(recent, fresh, loop_time()), [])
                    devices = {row["id"]: row for row in rows}
                    await transport.emit("BLE_DEVICES", {"devices": rows, "apple_nearby": iphone_hint})
                    error = ""
                    if len(errors) == 2:
                        error = radio_error(errors[0])
                    elif not rows and not iphone_hint:
                        error = "No nearby devices answered. On iPhone open Settings > Bluetooth and keep that screen open, then discover again."
                    await transport.emit("BLE_STATUS", {"status": "connected" if peripheral and peripheral.is_connected else "idle", "error": error})
                elif kind == "bt_pair":
                    device_id = command["payload"].get("device_id")
                    if device_id not in endpoints:
                        raise ValueError("Discover the phone again, then pair it")

                    def show_code(pin, device_id=device_id):
                        task = asyncio.create_task(transport.emit("BLE_PAIRING", {"device_id": device_id, "status": "confirm", "pin": pin}))
                        pending.add(task)
                        task.add_done_callback(pending.discard)

                    try:
                        async with radio:
                            await pair_device(endpoints[device_id], show_code)
                    except Exception as exc:
                        message = str(exc) if isinstance(exc, ValueError) else radio_error(exc)
                        await transport.emit("BLE_PAIRING", {"device_id": device_id, "status": "failed", "error": message[:300]})
                        continue
                    if device_id in devices:
                        devices[device_id]["paired"] = True
                    await transport.emit("BLE_PAIRING", {"device_id": device_id, "status": "paired"})
                elif kind == "ble_connect":
                    device_id = command["payload"].get("device_id")
                    if device_id not in devices or not devices[device_id]["gatt"]:
                        raise ValueError("Choose a DentaVerse GATT peripheral from the latest scan")
                    if peripheral:
                        await peripheral.disconnect()
                    await transport.emit("BLE_STATUS", {"status": "connecting"})
                    loop = asyncio.get_running_loop()
                    def disconnected(_):
                        loop.call_soon_threadsafe(lambda: asyncio.create_task(transport.emit("BLE_STATUS", {"status": "disconnected"})))
                    peripheral = BleakClient(device_id, disconnected_callback=disconnected, timeout=15)
                    await peripheral.connect()
                    value = await peripheral.read_gatt_char(USER_ID_UUID)
                    user_id = parse_user_id(bytes(value))
                    # Do not switch workspace ownership based on a delayed read from an older session.
                    if command["session_id"] != transport.session_id:
                        await peripheral.disconnect()
                        continue
                    await transport.emit("USER_IDENTIFIED", {"user_id": user_id}, command["session_id"], wait_ack=True)
                    await transport.emit("BLE_STATUS", {"status": "connected"})
                elif kind == "ble_disconnect":
                    if peripheral:
                        await peripheral.disconnect()
                        peripheral = None
                    await transport.emit("BLE_STATUS", {"status": "disconnected"})
            except Exception as exc:
                await transport.emit("BLE_STATUS", {"status": "error", "error": radio_error(exc)[:300]})
    finally:
        for task in (presence, network):
            task.cancel()
        await asyncio.gather(presence, network, return_exceptions=True)
        if peripheral and peripheral.is_connected:
            await peripheral.disconnect()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(run(args.port))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
