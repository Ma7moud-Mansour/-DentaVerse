"""ArUco marker orientation: the only part of a tracked physical prop YOLO's box cannot give.

Marker images here are generated in-process (cv2.aruco.generateImageMarker), not photographed --
they prove the detection and angle math are correct, not that a printed marker survives a real
camera's lighting, focus or motion blur.
"""
import cv2
import numpy as np
import pytest

from backend import aruco


def marker_frame(marker_id=3, angle_deg=0.0, size=120, canvas=480, cx=240, cy=240):
    """A canvas-sized BGR frame with one ArUco marker drawn at (cx, cy), rotated by angle_deg.
    The marker is padded with a white margin before rotating -- rotating a square tile with no
    margin clips its corners outside the frame, cutting into the marker's own border pattern."""
    pad = int(size * 0.5)
    padded = pad * 2 + size
    tile = cv2.aruco.generateImageMarker(aruco._dictionary(), marker_id, size)
    canvas_tile = np.full((padded, padded), 255, dtype=np.uint8)
    canvas_tile[pad:pad + size, pad:pad + size] = tile
    tile = cv2.cvtColor(canvas_tile, cv2.COLOR_GRAY2BGR)
    matrix = cv2.getRotationMatrix2D((padded / 2, padded / 2), -angle_deg, 1.0)
    rotated = cv2.warpAffine(tile, matrix, (padded, padded), borderValue=(255, 255, 255))
    frame = np.full((canvas, canvas, 3), 255, dtype=np.uint8)
    x0, y0 = cx - padded // 2, cy - padded // 2
    frame[y0:y0 + padded, x0:x0 + padded] = rotated
    return frame


def test_no_marker_returns_none():
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    assert aruco.detect_angle(blank) is None


@pytest.mark.parametrize("angle", [0, 45, 90, 180, 270])
def test_detected_angle_tracks_a_known_rotation(angle):
    frame = marker_frame(angle_deg=angle)
    detected = aruco.detect_angle(frame)
    assert detected is not None
    # Printed-marker detection has real pixel-level noise; a few degrees of slack is expected.
    diff = min(abs(detected - angle), 360 - abs(detected - angle))
    assert diff < 5


def test_bbox_rejects_a_marker_outside_it():
    frame = marker_frame(cx=350, cy=350)
    assert aruco.detect_angle(frame, bbox=(0, 0, 100, 100)) is None
    assert aruco.detect_angle(frame, bbox=(300, 300, 480, 480)) is not None


def test_a_second_marker_elsewhere_is_ignored_when_bbox_is_given():
    frame = marker_frame(marker_id=1, cx=120, cy=120)
    tile = cv2.cvtColor(cv2.aruco.generateImageMarker(aruco._dictionary(), 2, 100), cv2.COLOR_GRAY2BGR)
    frame[350:450, 350:450] = tile
    assert aruco.detect_angle(frame, bbox=(0, 0, 240, 240)) is not None
    assert aruco.detect_angle(frame, bbox=(0, 0, 50, 50)) is None
