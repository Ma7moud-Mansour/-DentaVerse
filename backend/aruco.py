"""Orientation for a physical prop via a printed ArUco marker.

A YOLO bounding box gives position and rough size but no rotation -- the box stays axis-aligned
no matter how the object is turned. Sticking one small, flat 4x4_50 ArUco marker to the prop's
top face (see docs/aruco-marker-setup.md for printing and placement) lets us read the marker's
own rotation in the image plane and use that as the object's heading.
"""
import math

DICTIONARY = None  # Built lazily: constructing it touches cv2.aruco, kept out of import time.


def _dictionary():
    global DICTIONARY
    if DICTIONARY is None:
        import cv2
        DICTIONARY = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    return DICTIONARY


def detect_angle(frame, bbox=None):
    """frame: a BGR image (or a crop of one). bbox, if given, is (x1, y1, x2, y2) in frame pixels
    -- only a marker whose center falls inside it counts, so a marker elsewhere in view (on a
    second prop, or the background) is never mistaken for this object's own orientation.
    Returns degrees in [0, 360), measured from the marker's own top edge, or None if no marker
    is visible. The absolute angle is only meaningful relative to itself over time (a rotation
    delta), not to any real-world compass direction."""
    import cv2
    detector = cv2.aruco.ArucoDetector(_dictionary(), cv2.aruco.DetectorParameters())
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    corners, ids, _ = detector.detectMarkers(gray)
    if ids is None or len(ids) == 0:
        return None
    for marker in corners:
        points = marker[0]
        cx, cy = points[:, 0].mean(), points[:, 1].mean()
        if bbox is not None:
            x1, y1, x2, y2 = bbox
            if not (x1 <= cx <= x2 and y1 <= cy <= y2):
                continue
        # Top edge: corner 0 -> corner 1 in OpenCV's marker corner ordering (clockwise from top-left).
        dx, dy = points[1][0] - points[0][0], points[1][1] - points[0][1]
        return math.degrees(math.atan2(dy, dx)) % 360
    return None
