"""Unit quaternions (x, y, z, w) in scene axes: x right, y up, z toward the viewer."""
import math

IDENTITY = (0.0, 0.0, 0.0, 1.0)


def normalized(q):
    norm = math.sqrt(sum(v * v for v in q))
    return tuple(v / norm for v in q) if norm > 1e-9 else IDENTITY


def multiply(a, b):
    """Turn by b first, then by a."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw*bx + ax*bw + ay*bz - az*by, aw*by - ax*bz + ay*bw + az*bx,
            aw*bz + ax*by - ay*bx + az*bw, aw*bw - ax*bx - ay*by - az*bz)


def inverse(q):
    return (-q[0], -q[1], -q[2], q[3])


def from_vector(v):
    """Rotation vector: axis times angle in radians."""
    size = math.sqrt(sum(c * c for c in v))
    if size < 1e-9:
        return IDENTITY
    scale = math.sin(size / 2) / size
    return (v[0]*scale, v[1]*scale, v[2]*scale, math.cos(size / 2))


def to_vector(q):
    """Shortest rotation vector of q, so 359 degrees one way reads as 1 degree the other way."""
    if q[3] < 0:
        q = tuple(-v for v in q)
    size = math.sqrt(q[0]**2 + q[1]**2 + q[2]**2)
    if size < 1e-9:
        return (0.0, 0.0, 0.0)
    scale = 2 * math.atan2(size, q[3]) / size
    return (q[0]*scale, q[1]*scale, q[2]*scale)


def from_axes(x, y, z):
    """Quaternion of the rotation whose columns are the given orthonormal axes."""
    m00, m10, m20 = x
    m01, m11, m21 = y
    m02, m12, m22 = z
    # The four products below are 4*c*c for each component; dividing by the largest is stable.
    squares = (1+m00-m11-m22, 1-m00+m11-m22, 1-m00-m11+m22, 1+m00+m11+m22)
    largest = max(range(4), key=squares.__getitem__)
    rows = ((squares[0], m01+m10, m02+m20, m21-m12), (m01+m10, squares[1], m12+m21, m02-m20),
            (m02+m20, m12+m21, squares[2], m10-m01), (m21-m12, m02-m20, m10-m01, squares[3]))
    return normalized(rows[largest])


def from_angles(yaw, pitch, roll):
    """Degrees, applied like the scene does: rotateY(yaw), rotateX(pitch), rotateZ(roll)."""
    y, x, z = (math.radians(v) / 2 for v in (yaw, pitch, roll))
    return multiply(multiply((0, math.sin(y), 0, math.cos(y)), (math.sin(x), 0, 0, math.cos(x))),
                    (0, 0, math.sin(z), math.cos(z)))


# The specimen is drawn with rotateX(pitch + 0.15 rad), rotateY(yaw - 0.4 rad), rotateZ(roll).
SPECIMEN_TILT, SPECIMEN_TURN = math.degrees(.15), -math.degrees(.4)


def from_specimen(yaw, pitch, roll):
    x, y, z = (math.radians(v) / 2 for v in (pitch + SPECIMEN_TILT, yaw + SPECIMEN_TURN, roll))
    return multiply(multiply((math.sin(x), 0, 0, math.cos(x)), (0, math.sin(y), 0, math.cos(y))),
                    (0, 0, math.sin(z), math.cos(z)))


def to_specimen(q):
    """Stored specimen angles of a scene turn, choosing the pair that keeps the tilt within a quarter turn."""
    x, y, z, w = normalized(q)
    sine = max(-1.0, min(1.0, 2 * (x*z + w*y)))
    if abs(sine) > .999999:
        a, b, c = math.atan2(2 * (y*z + w*x), 1 - 2 * (x*x + z*z)), math.asin(sine), 0.0
    else:
        a = math.atan2(2 * (w*x - y*z), 1 - 2 * (x*x + y*y))
        b, c = math.asin(sine), math.atan2(2 * (w*z - x*y), 1 - 2 * (y*y + z*z))
    if abs(a) > math.pi / 2:
        a, b, c = a + math.pi, math.pi - b, c + math.pi
    def wrap(v):
        return (v + 180) % 360 - 180
    return {"yaw": wrap(math.degrees(b) - SPECIMEN_TURN), "pitch": wrap(math.degrees(a)) - SPECIMEN_TILT, "roll": wrap(math.degrees(c))}


def to_angles(q):
    x, y, z, w = normalized(q)
    sine = max(-1.0, min(1.0, 2 * (w*x - y*z)))
    if abs(sine) > .999999:  # Straight up or down: yaw and roll are the same turn.
        yaw, roll = math.atan2(-2 * (x*z - w*y), 1 - 2 * (y*y + z*z)), 0.0
    else:
        yaw = math.atan2(2 * (x*z + w*y), 1 - 2 * (x*x + y*y))
        roll = math.atan2(2 * (x*y + w*z), 1 - 2 * (x*x + z*z))
    return {"yaw": math.degrees(yaw), "pitch": math.degrees(math.asin(sine)), "roll": math.degrees(roll)}
