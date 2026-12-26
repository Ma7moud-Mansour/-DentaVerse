import { useEffect, useRef, useState } from "react";
import { MousePointer2 } from "lucide-react";

/*
 * Hand pointer: the camera already tracks 21 points per hand (MediaPipe). The palm centre of
 * the preferred hand moves an on-screen pointer and a thumb–index pinch acts as the mouse
 * button: pinch and release = click, pinch and move = drag (sliders, scrolling, rotating the
 * specimen). Over the 3D specimen in Live hand controls the pinch grabs the tooth instead,
 * so the coordinator is told which zone the pointer is in.
 */

const PINCH_DOWN = 0.33; // thumb–index distance / palm width
const PINCH_UP = 0.48; // hysteresis: release only when clearly open
const DRAG_START = 30; // px the hand must travel while pinched before a click becomes a drag
const LOST_AFTER = 700; // ms without the hand before the pointer fades
const CLICK_MAX = 1500; // ms: a longer hold is a hold or drag, never a click
// Steadiness: the camera finds the palm a few pixels off on every frame. Movements smaller than
// the dead zone are treated as that noise; a hand closing towards a pinch gets a wider one so
// the pointer stays on the button being clicked.
const DEAD_ZONE = 7; // px
const DEAD_ZONE_CLOSING = 16; // px while thumb and index are closing in
const CLOSING = 0.6; // pinch ratio below which the hand is "about to click"
const STICKY = 14; // px: a control stays targeted this far outside its edge
// Comfortable reach: the part of the camera image that maps to the whole screen. A wider box
// means more hand travel per pixel, so finer control.
const REACH = {
  right: { x0: 0.3, x1: 0.9, y0: 0.16, y1: 0.76 },
  left: { x0: 0.1, x1: 0.7, y0: 0.16, y1: 0.76 },
};
const CLICKABLE =
  'button, a[href], input, select, textarea, summary, label, [role="button"], [role="tab"], [role="option"], .three-mount canvas';

/** One Euro filter (in screen pixels): steady when the hand is still, responsive when it moves. */
class OneEuro {
  constructor(minCutoff = 1.2, beta = 0.02, dCutoff = 1) {
    Object.assign(this, { minCutoff, beta, dCutoff, x: null, dx: 0, t: null });
  }
  static alpha(cutoff, dt) {
    const tau = 1 / (2 * Math.PI * cutoff);
    return 1 / (1 + tau / dt);
  }
  filter(value, t) {
    if (this.x === null || this.t === null || t <= this.t) {
      this.x = value;
      this.t = t;
      return value;
    }
    const dt = Math.min(0.25, t - this.t);
    const dx = (value - this.x) / dt;
    this.dx += OneEuro.alpha(this.dCutoff, dt) * (dx - this.dx);
    const cutoff = this.minCutoff + this.beta * Math.abs(this.dx);
    this.x += OneEuro.alpha(cutoff, dt) * (value - this.x);
    this.t = t;
    return this.x;
  }
  reset() {
    this.x = null;
    this.t = null;
    this.dx = 0;
  }
}

function pointerEvent(type, x, y, buttons) {
  return new PointerEvent(type, {
    bubbles: true,
    cancelable: true,
    composed: true,
    clientX: x,
    clientY: y,
    pointerId: 77,
    pointerType: "mouse",
    isPrimary: true,
    button: 0,
    buttons,
  });
}

/** Soft dead zone: the point follows only the part of a movement beyond the radius, so it never jumps. */
export function settle(anchor, target, radius) {
  if (!anchor) return { ...target };
  const dx = target.x - anchor.x,
    dy = target.y - anchor.y;
  const distance = Math.hypot(dx, dy);
  if (distance <= radius) return anchor;
  const k = (distance - radius) / distance;
  return { x: anchor.x + dx * k, y: anchor.y + dy * k };
}

function nearRect(element, x, y, margin) {
  const r = element.getBoundingClientRect();
  return x >= r.left - margin && x <= r.right + margin && y >= r.top - margin && y <= r.bottom + margin;
}

function scrollParent(element) {
  for (let node = element; node && node !== document.body; node = node.parentElement) {
    const style = getComputedStyle(node);
    if (/(auto|scroll)/.test(style.overflowY) && node.scrollHeight > node.clientHeight + 2)
      return node;
  }
  return document.scrollingElement;
}

/** Set a React-controlled value the way a real user edit would. */
function setNativeValue(input, value) {
  const proto = input instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value").set.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new Event("change", { bubbles: true }));
}

function setRange(input, x) {
  const rect = input.getBoundingClientRect();
  const min = Number(input.min || 0),
    max = Number(input.max || 100),
    step = Number(input.step) || 1;
  const ratio = Math.min(1, Math.max(0, (x - rect.left) / rect.width));
  const value = Math.round((min + ratio * (max - min)) / step) * step;
  if (String(value) !== input.value) setNativeValue(input, String(Number(value.toFixed(4))));
}

function activate(element) {
  if (element instanceof HTMLSelectElement) {
    // A native drop-down cannot be opened by script; each pinch selects the next option.
    const next = (element.selectedIndex + 1) % element.options.length;
    setNativeValue(element, element.options[next].value);
    return;
  }
  if (element instanceof HTMLInputElement && !["checkbox", "radio", "button", "submit", "range"].includes(element.type)) {
    element.focus();
    return;
  }
  element.click();
}

export function useHandPointerPreference() {
  const [on, setOn] = useState(() => {
    try {
      return localStorage.getItem("dv-hand-pointer") !== "off";
    } catch {
      return true;
    }
  });
  const toggle = () =>
    setOn((value) => {
      try {
        localStorage.setItem("dv-hand-pointer", value ? "off" : "on");
      } catch {
        /* optional preference */
      }
      return !value;
    });
  return { on, toggle };
}

export function HandPointerToggle({ pointer, available }) {
  return (
    <button
      className={`pointer-toggle ${available ? "" : "unavailable"}`}
      onClick={pointer.toggle}
      aria-pressed={pointer.on}
      title={
        !available
          ? "Hand pointer: start the camera first"
          : pointer.on
            ? "Hand pointer on · move your palm, pinch to click"
            : "Hand pointer off"
      }
    >
      <MousePointer2 size={16} />
    </button>
  );
}

export default function HandPointer({ state, send, enabled }) {
  const pose = state?.vision?.pose;
  const side = state?.vision?.dominant_hand === "left" ? "left" : "right";
  const s = state?.session;
  const handStage = s?.mode === "hand" && s?.screen === "workbench" && s?.isolated && !s?.paused;
  // The hand that holds an instrument or the tooth is busy: it must not click, hover or be drawn as a
  // pointer while it travels over the panels.
  const holding = Boolean(
    handStage && state?.hand_control?.hands?.includes(side) &&
      ["moving_tool", "rotating", "bimanual"].includes(state.hand_control.phase),
  );
  const ring = useRef(null);
  const live = useRef({
    fx: new OneEuro(),
    fy: new OneEuro(),
    target: null,
    shown: null,
    seen: 0,
    pinched: false,
    down: null,
    hover: null,
    zone: "off",
    sentZone: "off",
    zoneSince: 0,
    open: true,
    spent: false, // Closed since a hold; must open before it can click.
  });
  const latest = useRef({ send, handStage, enabled, holding });
  latest.current = { send, handStage, enabled, holding };
  const [mode, setMode] = useState("hidden");

  // Ingest each camera preview (~15 per second).
  useEffect(() => {
    const L = live.current;
    if (!enabled) return;
    const hand = pose?.hands?.find((h) => h.id === side && h.in_frame);
    if (!hand) return;
    const reach = REACH[side];
    const t = pose.timestamp;
    const nx = Math.min(1, Math.max(0, (hand.center.x - reach.x0) / (reach.x1 - reach.x0)));
    const ny = Math.min(1, Math.max(0, (hand.center.y - reach.y0) / (reach.y1 - reach.y0)));
    const ratio = hand.pinch_ratio;
    const filtered = { x: L.fx.filter(nx * innerWidth, t), y: L.fy.filter(ny * innerHeight, t) };
    // Closing the fingers and holding the pinch keep the wide dead zone, so the click stays put.
    const radius = L.down?.dragging ? 2 : L.pinched || ratio < CLOSING ? DEAD_ZONE_CLOSING : DEAD_ZONE;
    L.target = settle(L.target, filtered, radius);
    // Click or drag is decided by how far the hand itself moved since the pinch, never by the
    // on-screen pointer still catching up with the hand.
    const down = L.down;
    if (down && !down.dragging && down.hand && Math.hypot(L.target.x - down.hand.x, L.target.y - down.hand.y) > DRAG_START)
      down.dragging = true;
    L.seen = performance.now();
    L.open = hand.gesture === "open_palm" || hand.gesture === "neutral";
    // Both hands pinching is the two-hand zoom, not a click. That zoom exists only in Live hand
    // controls; elsewhere the other hand is ignored (it may be holding the phone during linking).
    const other = pose.hands.find((h) => h.id !== side && h.in_frame);
    const zooming = latest.current.handStage && other && other.pinch_ratio < PINCH_UP;
    if (latest.current.holding) {
      if (L.pinched) release(L, true);
      L.spent = true;
      return;
    }
    if (L.spent && ratio > PINCH_UP && hand.gesture !== "fist") L.spent = false;
    if (!L.pinched && !L.spent && ratio < PINCH_DOWN && hand.gesture !== "fist" && !zooming) press(L);
    else if (L.pinched && (ratio > PINCH_UP || zooming)) release(L, zooming);
  }, [pose?.timestamp, enabled, side]);

  function elementAt(x, y) {
    const element = document.elementFromPoint(x, y);
    return element?.closest?.(".hand-pointer") ? null : element;
  }

  function zoneOf(element) {
    if (!element) return "ui";
    const onStage = element.closest(".specimen:not(.compact)") && !element.closest("button, a, input, [role=button]");
    return onStage ? "stage" : "ui";
  }

  function press(L) {
    L.pinched = true;
    const point = L.shown ?? L.target;
    if (!point) return;
    // A pinch just beside the highlighted control still presses it.
    const under = elementAt(point.x, point.y);
    const element = !under?.closest?.(CLICKABLE) && L.hover && nearRect(L.hover, point.x, point.y, STICKY) ? L.hover : under;
    // Over the specimen in Live hand controls the pinch grabs the tooth (handled by the coordinator).
    const grab = latest.current.handStage && zoneOf(element) === "stage";
    L.down = {
      x: point.x,
      y: point.y,
      hand: L.target ? { ...L.target } : null,
      element,
      grab,
      dragging: false,
      scroller: null,
      lastY: point.y,
      at: performance.now(),
    };
    if (!element || grab) return;
    element.dispatchEvent(pointerEvent("pointerdown", point.x, point.y, 1));
    element.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, clientX: point.x, clientY: point.y }));
    if (element instanceof HTMLInputElement && element.type === "range") {
      L.down.range = element;
      setRange(element, point.x);
    }
  }

  function release(L, cancel = false) {
    L.pinched = false;
    const down = L.down;
    L.down = null;
    if (!down || down.grab || !down.element) return;
    const held = cancel || (!down.dragging && performance.now() - down.at > CLICK_MAX);
    if (held) down.dragging = true;
    // A click lands where the pointer was held still, not where the hand has drifted to.
    const point = down.dragging && L.shown ? L.shown : { x: down.x, y: down.y };
    down.element.dispatchEvent(pointerEvent(held ? "pointercancel" : "pointerup", point.x, point.y, 0));
    down.element.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, clientX: point.x, clientY: point.y }));
    if (!down.dragging && !down.range) {
      const target = down.element.closest(CLICKABLE.replace(", .three-mount canvas", "")) ?? null;
      if (target && !target.disabled) {
        activate(target);
        ripple(point);
      }
    }
  }

  function ripple(point) {
    const dot = document.createElement("span");
    dot.className = "hand-ripple";
    dot.style.transform = `translate(${point.x}px, ${point.y}px)`;
    document.body.appendChild(dot);
    setTimeout(() => dot.remove(), 450);
  }

  // Animate between camera samples and keep hover / drag / zone up to date.
  useEffect(() => {
    if (!enabled) {
      setMode("hidden");
      return undefined;
    }
    let frame;
    const L = live.current;
    const tick = () => {
      frame = requestAnimationFrame(tick);
      const now = performance.now();
      const visible = L.target && now - L.seen < LOST_AFTER;
      if (!visible) {
        if (L.pinched) release(L);
        if (L.hover) L.hover.classList.remove("hand-hover");
        L.hover = null;
        L.fx.reset();
        L.fy.reset();
        L.target = null;
        L.shown = null;
        setMode((m) => (m === "hidden" ? m : "hidden"));
        syncZone(L, "off", now);
        return;
      }
      const shown = L.shown ?? { ...L.target };
      shown.x += (L.target.x - shown.x) * 0.5;
      shown.y += (L.target.y - shown.y) * 0.5;
      // Keep a pinch still for clicking until the hand clearly drags.
      // (The pointer catches up quietly behind a held click, so a drag starts from where the hand is.)
      let display = shown;
      if (L.down && !L.down.dragging) display = { x: L.down.x, y: L.down.y };
      else if (L.down && !L.down.started) {
        L.down.started = true; // First frame of a drag: scroll from here, without a jump.
        L.down.lastY = shown.y;
      }
      L.shown = shown;
      if (ring.current) ring.current.style.transform = `translate(${display.x}px, ${display.y}px)`;

      if (latest.current.holding) {
        L.hover?.classList.remove("hand-hover");
        L.hover = null;
        setMode((m) => (m === "hidden" ? m : "hidden"));
        syncZone(L, "stage", now);
        return;
      }
      const element = elementAt(display.x, display.y);
      const zone = zoneOf(element);
      const grabbing = latest.current.handStage && zone === "stage";
      // Hover highlight on the control under the pointer.
      let clickable = grabbing ? null : element?.closest?.(CLICKABLE) ?? null;
      // Keep the highlighted control while the pointer is just outside it, so small tremor does not lose it.
      if (!clickable && !grabbing && L.hover?.isConnected && nearRect(L.hover, display.x, display.y, STICKY)) clickable = L.hover;
      if (clickable !== L.hover) {
        L.hover?.classList.remove("hand-hover");
        clickable?.classList.add("hand-hover");
        L.hover = clickable;
      }
      const down = L.down;
      // The 3D jaw names the tooth under the pointer, so it needs moves without a pinch too.
      if (!down && element?.matches("[data-hand-hover]"))
        element.dispatchEvent(pointerEvent("pointermove", display.x, display.y, 0));
      if (down && !down.grab && down.element && down.dragging) {
        if (down.range) setRange(down.range, display.x);
        else if (down.element.closest(".specimen, [data-hand-hover]") || down.element.closest(".instrument-grab")) {
          down.element.dispatchEvent(pointerEvent("pointermove", display.x, display.y, 1));
        } else {
          down.scroller ??= scrollParent(down.element);
          down.scroller.scrollTop -= display.y - down.lastY;
          down.lastY = display.y;
        }
      }
      setMode(grabbing ? (L.pinched ? "grab-active" : "grab") : L.pinched ? "pressed" : clickable ? "hover" : "idle");
      // Zone changes only with a relaxed hand, so a grab is never cut off mid-move.
      if (!L.pinched && L.open) syncZone(L, latest.current.handStage ? zone : "off", now);
    };
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      L.hover?.classList.remove("hand-hover");
      L.hover = null;
      if (L.pinched) release(L);
      syncZone(L, "off", performance.now());
    };
  }, [enabled]);

  function syncZone(L, zone, now) {
    if (zone !== L.zone) {
      L.zone = zone;
      L.zoneSince = now;
    }
    if (L.zone !== L.sentZone && now - L.zoneSince > 160) {
      L.sentZone = L.zone;
      latest.current.send("pointer_zone", { zone: L.zone });
    }
  }

  if (!enabled) return null;
  return (
    <div
      ref={ring}
      className={`hand-pointer ${mode}`}
      aria-hidden="true"
      data-mode={mode}
    >
      <span className="hand-pointer-dot" />
      {(mode === "grab" || mode === "grab-active") && <span className="hand-pointer-label">✋</span>}
    </div>
  );
}
