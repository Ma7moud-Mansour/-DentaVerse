"""Orientation for a physical prop via a printed ArUco marker.

A YOLO bounding box gives position and rough size but no rotation -- the box stays axis-aligned
no matter how the object is turned. Sticking one small, flat 4x4_50 ArUco marker to the prop's
top face (see docs/aruco-marker-setup.md for printing and placement) lets us read the marker's
own rotation in the image plane and use that as the object's heading.
"""
import math

DICTIONARY = None  # Built lazily: constructing it touches cv2.aruco, kept out of import time.
DETECTOR = None


def _dictionary():
    global DICTIONARY
    if DICTIONARY is None:
        import cv2
        DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    return DICTIONARY


def _detector():
    global DETECTOR
    if DETECTOR is None:
        import cv2
        DETECTOR = cv2.aruco.ArucoDetector(_dictionary(), cv2.aruco.DetectorParameters())
    return DETECTOR


def detect_angle(frame, bbox=None):
    """frame: a BGR image (or a crop of one). bbox, if given, is (x1, y1, x2, y2) in frame pixels
    -- only a marker whose center falls inside it counts, so a marker elsewhere in view (on a
    second prop, or the background) is never mistaken for this object's own orientation.
    Returns degrees in [0, 360), measured from the marker's own top edge, or None if no marker
    is visible. The absolute angle is only meaningful relative to itself over time (a rotation
    delta), not to any real-world compass direction."""
    import cv2
    ox, oy = 0, 0
    region = frame
    if bbox is not None:
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = bbox
        # Pad the crop so markers whose center is inside the YOLO box stay fully visible.
        pad = 32
        cx1 = max(0, int(math.floor(x1)) - pad)
        cy1 = max(0, int(math.floor(y1)) - pad)
        cx2 = min(width, int(math.ceil(x2)) + pad)
        cy2 = min(height, int(math.ceil(y2)) + pad)
        if cx2 <= cx1 or cy2 <= cy1:
            return None
        ox, oy = cx1, cy1
        region = frame[cy1:cy2, cx1:cx2]
    gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY) if region.ndim == 3 else region
    corners, ids, _ = _detector().detectMarkers(gray)
    if ids is None or len(ids) == 0:
        return None
    for marker in corners:
        points = marker[0]
        cx, cy = points[:, 0].mean() + ox, points[:, 1].mean() + oy
        if bbox is not None:
            x1, y1, x2, y2 = bbox
            if not (x1 <= cx <= x2 and y1 <= cy <= y2):
                continue
        # Top edge: corner 0 -> corner 1 in OpenCV's marker corner ordering (clockwise from top-left).
        dx, dy = points[1][0] - points[0][0], points[1][1] - points[0][1]
        return math.degrees(math.atan2(dy, dx)) % 360
    return None
