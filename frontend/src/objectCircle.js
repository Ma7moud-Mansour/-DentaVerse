// Coordinates are in image heights so a physical circle stays round on wide video.
// Look for a closed loop, allowing either direction and an arbitrary starting angle.
function isLoop(points, start) {
  const end = points.at(-1);
  const first = points[start];
  if (
    end.t - first.t < 0.65 ||
    Math.hypot(end.x - first.x, end.y - first.y) > 0.16
  )
    return false;
  let left = Infinity,
    right = -Infinity,
    top = Infinity,
    bottom = -Infinity;
  for (let i = start; i < points.length; i++) {
    const { x, y } = points[i];
    left = Math.min(left, x);
    right = Math.max(right, x);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y);
  }
  const w = right - left,
    h = bottom - top;
  if (Math.min(w, h) < 0.15 || Math.max(w, h) > 2 * Math.min(w, h))
    return false;
  const cx = (left + right) / 2,
    cy = (top + bottom) / 2;
  let prev,
    turn = 0,
    travel = 0;
  for (let i = start; i < points.length; i++) {
    const x = ((points[i].x - cx) * 2) / w,
      y = ((points[i].y - cy) * 2) / h;
    const radius = Math.hypot(x, y);
    if (radius < 0.55 || radius > 1.36) return false;
    const angle = Math.atan2(y, x);
    if (prev !== undefined) {
      const delta = Math.atan2(Math.sin(angle - prev), Math.cos(angle - prev));
      if (Math.abs(delta) > 1.5) return false;
      turn += delta;
      travel += Math.abs(delta);
    }
    prev = angle;
  }
  return Math.abs(turn) >= 5.75 && Math.abs(turn) >= 0.8 * travel;
}

export class ObjectCircle {
  points = [];
  update(pose) {
    const obj = pose?.object;
    const t = pose?.timestamp;
    if (!obj || !Number.isFinite(t)) {
      this.points = [];
      return false;
    }
    const aspect = pose.image?.width / pose.image?.height || 4 / 3;
    const x = obj.cx * aspect,
      y = obj.cy;
    const last = this.points.at(-1);
    if (
      last &&
      (last.id !== obj.track_id ||
        t - last.t > 1.2 ||
        t < last.t ||
        last.aspect !== aspect)
    )
      this.points = [];
    else if (
      last &&
      (last.t === t || Math.hypot(x - last.x, y - last.y) < 0.012)
    )
      return false;
    // Ignore repeated YOLO samples and only keep the last ten seconds of movement.
    while (
      this.points.length &&
      (t - this.points[0].t > 10 || this.points.length >= 160)
    )
      this.points.shift();
    const point = { x, y, t, aspect, id: obj.track_id };
    this.points.push(point);
    for (let start = this.points.length - 8; start >= 0; start--) {
      if (isLoop(this.points, start)) {
        this.points = [point];
        return true;
      }
    }
    return false;
  }
}
