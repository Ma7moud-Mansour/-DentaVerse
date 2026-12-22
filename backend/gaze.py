"""Per-session nine-point webcam gaze calibration. Estimates, never clinical eye tracking."""
import math
import time
from collections import deque
import numpy as np

TARGETS = [(x, y) for y in (0.16, 0.5, 0.84) for x in (0.16, 0.5, 0.84)]


class GazeCalibration:
    def __init__(self):
        self.reset()

    def reset(self):
        self.matrix = None
        self.points = []
        self.samples = []
        self.history = deque(maxlen=180)
        self.collect_since = None
        self.active = False
        self.rmse = None
        self.error = None
        self.region = None
        self.last = None
        self.latest = None

    def start(self):
        self.reset()
        self.active = True

    def collect(self, now):
        if not self.active or self.collect_since is not None:
            raise ValueError('Start calibration or finish the current target first')
        self.samples = []
        self.collect_since = now + 0.5  # Allow the eyes to settle on the target.
        self.error = None

    def update(self, raw, now):
        self.last = now if raw is not None else None
        self.latest = None
        if self.collect_since is not None and now-self.collect_since > 5:
            self.collect_since = None
            self.samples = []
            self.error = "Eyes not tracked reliably. Look at the camera, then retry this target."
        if raw is None:
            return
        if self.active and self.collect_since is not None and now >= self.collect_since:
            self.samples.append((raw['x'], raw['y']))
            if now-self.collect_since >= 0.8 and len(self.samples) >= 8:
                values = np.asarray(self.samples)
                self.collect_since = None
                if float(values.std(axis=0).max()) > 0.18:
                    self.error = 'Keep your head still and look at the target. Try this point again.'
                    return
                self.points.append(values.mean(axis=0).tolist())
                if len(self.points) == len(TARGETS):
                    try:
                        self.fit(self.points, TARGETS)
                        self.active = False
                    except ValueError as exc:
                        self.error = str(exc)
                        self.active = False
        if self.matrix is not None:
            x, y = np.array([raw['x'], raw['y'], 1.0]) @ self.matrix
            self.latest = {'x': round(max(0., min(1., float(x))), 4),
                           'y': round(max(0., min(1., float(y))), 4)}
            self.history.append((now, float(x), float(y)))

    def fit(self, source, targets):
        source = np.asarray([[x, y, 1.] for x, y in source])
        target = np.asarray(targets)
        matrix, _, rank, _ = np.linalg.lstsq(source, target, rcond=None)
        error = float(np.sqrt(np.mean(np.sum((source @ matrix-target)**2, axis=1))))
        if rank < 3 or np.linalg.cond(source) > 1e5 or not np.isfinite(matrix).all() or error > 0.18:
            self.matrix = None
            raise ValueError('Calibration was inconsistent. Restart, keep your head still, and look at every target.')
        self.matrix, self.rmse = matrix, round(error, 4)

    def snapshot(self, now):
        cells = [0]*81
        recent = [(x, y) for t, x, y in self.history if now-t <= 12.]
        for x, y in recent:
            c, r = min(8, max(0, int(x*9))), min(8, max(0, int(y*9)))
            cells[r*9+c] += 1
        peak = max(cells) or 1
        distracted = False
        fresh = self.last is not None and now-self.last < 1.5
        if self.region and len(recent) >= 30 and fresh:
            r = self.region
            inside = sum(r['left'] <= x <= r['right'] and r['top'] <= y <= r['bottom'] for x, y in recent)
            distracted = inside/len(recent) < 0.25
        return {'active': self.active, 'collecting': self.collect_since is not None,
                'index': len(self.points), 'target': TARGETS[min(len(self.points), 8)], 'total': 9,
                'ready': self.matrix is not None, 'rmse': self.rmse, 'error': self.error,
                'point': self.latest if fresh else None,
                'heatmap': {'grid': [round(v/peak, 3) for v in cells], 'size': 9, 'samples': len(recent),
                            'space': 'screen', 'distracted': distracted} if self.matrix is not None else None}
