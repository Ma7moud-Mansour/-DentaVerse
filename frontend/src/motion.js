// Hand motion bypasses React: every sensor frame reaches the 3D scene directly, while the
// surrounding interface re-renders at a calmer rate.
export function createMotionChannel() {
  const listeners = new Set();
  return {
    publish(message) {
      listeners.forEach((listener) => listener(message));
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

// Two chained low-pass stages keep on-screen speed continuous between sensor frames. A single
// stage lurches at each new frame and coasts until the next, which is what reads as stutter.
// The time constant follows the measured frame interval: just enough to bridge it, no more lag.
export function createPacer(initial = 1 / 30) {
  let interval = initial,
    last = null;
  return {
    arrived(now) {
      const gap = last === null ? null : (now - last) / 1000;
      last = now;
      if (gap !== null && gap > 0.005 && gap < 0.25)
        interval += 0.15 * (gap - interval);
    },
    alpha(dt) {
      const tau = Math.min(0.04, Math.max(0.02, interval * 0.7));
      return 1 - Math.exp(-dt / tau);
    },
  };
}
