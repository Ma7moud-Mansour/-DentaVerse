"""The jaw picker file and the catalog have to agree about every tooth."""
import json
import struct
from pathlib import Path

from backend.specimens import SPECIMENS

PUBLIC = Path(__file__).resolve().parents[1] / "frontend" / "public"
PERMANENT = {q * 10 + p for q in range(1, 5) for p in range(1, 9)}


def gltf(path):
    data = path.read_bytes()
    assert data[:4] == b"glTF"
    return json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])


def test_jaw_has_every_tooth_gums_bone_and_credit():
    jaw = gltf(PUBLIC / "models/jaw/jaw.glb")
    names = {node["name"] for node in jaw["nodes"] if "mesh" in node}
    assert names == {f"tooth_{n}" for n in PERMANENT} | {"gum_upper", "gum_lower", "bone_upper", "bone_lower"}
    assert all("rootLimit" in node["extras"] for node in jaw["nodes"] if node["name"].startswith("tooth_"))
    assert "DentVoxel" in jaw["asset"]["copyright"]


def test_scanned_teeth_open_their_own_shape():
    scanned = {key: value for key, value in SPECIMENS.items() if value.get("scan")}
    assert set(scanned) == {f"fdi_{n}" for n in (11, 15, 21, 25, 18, 28, 31, 32, 34, 35, 37, 38, 41, 42, 44, 45, 46, 47, 48)}
    for key, value in scanned.items():
        number = key.split("_")[1]
        assert value["model"].endswith(f"tooth_{number}.glb") and value["mirror"] is False
        tree = gltf(PUBLIC / value["model"].lstrip("/"))
        assert "DentVoxel" in tree["asset"]["copyright"]


def test_every_catalog_model_exists_and_none_borrows():
    assert all((PUBLIC / value["model"].lstrip("/")).is_file() for value in SPECIMENS.values())
    assert not [key for key, value in SPECIMENS.items() if "reference model" in value["label"]]
