import asyncio
import logging
import os
import sys

from backend.protocol import Message, read_frame, write_frame

log = logging.getLogger("dentaverse.worker")
PARENT_ENV = "DENTAVERSE_PARENT_PID"


def kernel32():
    """kernel32 with explicit handle types, so 64-bit handles are never cut to 32 bits."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.TerminateProcess.restype = wintypes.BOOL
    return kernel


class ParentWatch:
    """Tells whether the coordinator that started this worker is still running.

    Closing the DentaVerse window ends the server without a shutdown, which used to leave the
    camera and Bluetooth workers running (holding the camera, and later answering a new server
    with old code). On Windows the parent's process handle is opened once, so a reused process
    number can never look like the old server.
    """

    def __init__(self, pid: int):
        self.pid = pid
        self.handle = None
        if sys.platform == "win32":
            self.kernel = kernel32()
            self.handle = self.kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE

    def alive(self) -> bool:
        if sys.platform == "win32":
            if not self.handle:
                return False
            return self.kernel.WaitForSingleObject(self.handle, 0) != 0  # 0 = WAIT_OBJECT_0: the process ended.
        try:
            os.kill(self.pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    @classmethod
    def from_env(cls):
        value = os.environ.get(PARENT_ENV, "")
        return cls(int(value)) if value.isdigit() and int(value) > 0 else None


async def exit_with_parent(watch: "ParentWatch", interval: float = 2.0):
    while watch.alive():
        await asyncio.sleep(interval)
    log.info("DentaVerse server stopped; worker exits")  # Each log record is already flushed.
    if sys.platform == "win32":
        # A normal exit can hang while camera and model libraries unload; end the process outright,
        # as Task Manager would, and Windows releases the camera with it.
        kernel = kernel32()
        kernel.TerminateProcess(kernel.GetCurrentProcess(), 0)
    os._exit(0)


class WorkerClient:
    def __init__(self, source: str, port: int = 8766):
        self.source = source
        self.port = port
        self.writer = None
        self.session_id = None
        self.gesture_active = False
        self.auto_wave = False
        self.context: dict = {}
        self.epoch = 0
        self.hand = "right"
        self.generation = 0
        self.commands: asyncio.Queue = asyncio.Queue(maxsize=16)
        self.connected = asyncio.Event()
        self.pending: dict[str, asyncio.Future] = {}

    async def emit(self, kind: str, payload: dict, session_id: str | None = None, wait_ack: bool = False):
        if self.writer is None or not self.connected.is_set():
            if wait_ack:
                raise ConnectionError("Coordinator is disconnected")
            return False  # Never buffer sensor events across reconnects.
        message = Message(source=self.source, type=kind, session_id=session_id or self.session_id, payload=payload)
        if wait_ack:
            self.pending[message.event_id] = asyncio.get_running_loop().create_future()
        try:
            await write_frame(self.writer, message)
            if wait_ack:
                ack = await asyncio.wait_for(self.pending[message.event_id], 8)
                if ack.get("status") == "rejected":
                    raise ValueError(ack.get("error", "Event rejected"))
                return ack
            return True
        finally:
            self.pending.pop(message.event_id, None)

    async def _heartbeat(self):
        while True:
            await asyncio.sleep(5)
            if self.writer:
                await write_frame(self.writer, {"type": "heartbeat"})

    async def run(self):
        watch = ParentWatch.from_env()
        self._parent_task = asyncio.create_task(exit_with_parent(watch)) if watch else None
        while True:
            heartbeat = None
            try:
                reader, self.writer = await asyncio.open_connection("127.0.0.1", self.port)
                await write_frame(self.writer, {"type": "hello", "version": 1, "source": self.source})
                welcome = await read_frame(reader)
                if welcome.get("type") != "welcome":
                    raise ValueError("Coordinator did not accept worker")
                self.session_id = welcome["session_id"]
                self.hand = welcome.get("hand", "right")
                self.generation += 1
                self.connected.set()
                log.info("%s connected", self.source)
                heartbeat = asyncio.create_task(self._heartbeat())
                while True:
                    msg = await read_frame(reader)
                    if msg.get("type") == "context":
                        self.session_id = msg["session_id"]
                        self.gesture_active = msg["gesture_active"]
                        self.auto_wave = msg.get("auto_wave") is True
                        self.context = msg
                        self.epoch = msg["epoch"]
                        self.hand = msg.get("hand", self.hand)
                    elif msg.get("type") == "command":
                        try:
                            self.commands.put_nowait(msg)
                        except asyncio.QueueFull:
                            log.warning("Worker command queue full; retry the action")
                    elif msg.get("type") == "ack":
                        future = self.pending.get(msg.get("event_id"))
                        if future and not future.done():
                            future.set_result(msg)
                        elif msg.get("status") == "rejected":
                            log.warning("Event rejected: %s", msg.get("error"))
            except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.TimeoutError):
                log.info("Waiting for coordinator at 127.0.0.1:%d", self.port)
            finally:
                self.connected.clear()
                self.session_id = None
                self.gesture_active = False
                self.auto_wave = False
                self.context = {}
                for future in list(self.pending.values()):
                    if not future.done():
                        future.set_exception(ConnectionError("Coordinator disconnected before acknowledgement"))
                while not self.commands.empty():
                    self.commands.get_nowait()
                if heartbeat:
                    heartbeat.cancel()
                    await asyncio.gather(heartbeat, return_exceptions=True)
                if self.writer:
                    self.writer.close()
                    try:
                        await self.writer.wait_closed()
                    except OSError:
                        pass
                self.writer = None
            await asyncio.sleep(2)
