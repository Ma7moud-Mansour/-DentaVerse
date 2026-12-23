# Physical-prop orientation via an ArUco marker

YOLO plus ByteTrack (see [requirements](requirements.md) and `backend/yolo.py`) gives a tracked
prop's position and rough size, but its box is always axis-aligned — it carries no rotation.
Object mode (`backend/aruco.py`, `Engine._apply_object_rotation`) reads the prop's own rotation
instead, from one small, flat ArUco marker stuck to it.

## Printing the marker

- Dictionary: `cv2.aruco.DICT_4X4_50`, any id 0-49. `tools/` has no generator script yet; a marker
  can be produced with `cv2.aruco.generateImageMarker(dictionary, id, size_px)` in a short Python
  snippet, or any of the many free ArUco-marker generator pages.
- Print at roughly 3-5 cm across. Smaller is harder to resolve from a webcam at arm's length;
  larger starts to dominate the prop. Leave a plain white border around the black pattern at
  least as wide as one of its own cells — the detector needs that quiet zone.
- Keep it flat. A marker wrapped around a curved surface, or at a steep angle to the camera, loses
  the corner geometry the angle calculation depends on.

## Placing it on the prop

Stick it to the face of the prop that stays most consistently toward the camera during normal
handling (the top of a handheld tool, for example). Avoid areas that get gripped, since fingers
covering the marker mean no detection that frame — `object.angle` is simply `null` until the
marker is visible again, the same as losing YOLO's own track.

## What the software does with it

- `backend/aruco.detect_angle(frame, bbox)` only accepts a marker whose center falls inside the
  YOLO box already being tracked as "the object" — a second marker elsewhere in the room, or on a
  different prop, never gets mistaken for this one's heading.
- The angle itself is only meaningful as a *change* over time, not as a real-world compass
  direction — switching to Object mode (`set_mode`, `mode: "object"`) starts from the marker's
  current heading and maps every subsequent turn of the prop onto the same `rotation.yaw` a hand
  pinch-rotate would drive, including the sign a continuous turn should take across the 0/360 wrap.
- Losing the marker (fingers over it, prop turned face-away, poor lighting) pauses rotation rather
  than guessing — the UI reports "Show the marked side of the prop to the camera" until it is
  visible again, then starts a fresh delta from that sighting instead of jumping by whatever
  happened while it was gone.

## What this does **not** claim

This has been verified with marker images generated and rotated in software
(`tests/test_aruco.py`, `tests/test_yolo.py`, `tests/test_object_rotation.py`) — it proves the
detection and the rotation math are correct. It has not yet been verified against a printed
marker photographed by a live camera: lighting, focus, motion blur and print quality are real
variables a synthetic test image cannot stand in for. Treat this the same way the project treats
its other hardware-dependent features — correct in software, pending a hands-on check with the
real webcam and a printed marker before relying on it in a live demo.
