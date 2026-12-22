"""$1 unistroke recognizer (64-point, indicative-angle, golden-section search).
Independent implementation of Wobbrock, Wilson & Li, UIST 2007.
Reference: https://depts.washington.edu/acelab/proj/dollar/dollar.pdf
"""
import math

SIZE, COUNT = 250.0, 64


def resample(points, count=COUNT):
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    if lengths[-1] < 1e-9:
        raise ValueError('Draw a complete stroke, not a stationary point')
    result, segment = [], 1
    for i in range(count):
        distance = lengths[-1] * i / (count - 1)
        while segment < len(points) - 1 and lengths[segment] < distance:
            segment += 1
        span = lengths[segment] - lengths[segment - 1]
        fraction = (distance - lengths[segment - 1]) / span if span > 0 else 0
        a, b = points[segment - 1], points[segment]
        result.append((a[0] + fraction * (b[0] - a[0]), a[1] + fraction * (b[1] - a[1])))
    return result


def rotate(points, angle):
    cx, cy = (sum(p[d] for p in points) / len(points) for d in (0, 1))
    c, s = math.cos(angle), math.sin(angle)
    return [((x-cx)*c - (y-cy)*s + cx, (x-cx)*s + (y-cy)*c + cy) for x, y in points]


def normalize(points):
    points = resample(points)
    cx, cy = (sum(p[d] for p in points) / COUNT for d in (0, 1))
    points = rotate(points, -math.atan2(cy-points[0][1], cx-points[0][0]))
    xs, ys = zip(*points)
    width, height = max(xs)-min(xs), max(ys)-min(ys)
    points = [(x*SIZE/max(width, 1e-9), y*SIZE/max(height, 1e-9)) for x, y in points]
    cx, cy = (sum(p[d] for p in points) / COUNT for d in (0, 1))
    return [(x-cx, y-cy) for x, y in points]


def distance_at_angle(points, template, angle):
    return sum(math.dist(a, b) for a, b in zip(rotate(points, angle), template)) / COUNT


def best_distance(points, template):
    a, b = -math.pi/4, math.pi/4
    phi = (math.sqrt(5)-1)/2
    x1, x2 = phi*a+(1-phi)*b, (1-phi)*a+phi*b
    f1, f2 = distance_at_angle(points, template, x1), distance_at_angle(points, template, x2)
    while b-a > math.radians(2):
        if f1 < f2:
            b, x2, f2 = x2, x1, f1
            x1 = phi*a+(1-phi)*b
            f1 = distance_at_angle(points, template, x1)
        else:
            a, x1, f1 = x1, x2, f2
            x2 = (1-phi)*a+phi*b
            f2 = distance_at_angle(points, template, x2)
    return min(f1, f2)


def recognize(points, templates):
    candidate = normalize(points)
    distance, name = min((best_distance(candidate, path), name) for name, path in templates)
    return name, max(0.0, min(1.0, 1-distance/(0.5*math.hypot(SIZE, SIZE))))
