"""The jaw picker file and the catalog have to agree about every tooth."""
import json
import struct
from pathlib import Path

from backend.specimens import SPECIMENS

PUBLIC = Path(__file__).resolve().parents[1] / "frontend" / "public"
PERMANENT = {q * 10 + p for q in range(1, 5) for p in range(1, 8)}  # without wisdom teeth


def gltf(path):
    data = path.read_bytes()
    assert data[:4] == b"glTF"
    return json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]])


def test_jaw_has_every_tooth_gums_bone_and_credit():
    jaw = gltf(PUBLIC / "models/jaw/jaw.glb")
    names = {node["name"] for node in jaw["nodes"] if "mesh" in node}
    assert names == {f"tooth_{n}" for n in PERMANENT} | {"gum_upper", "gum_lower", "bone_upper", "bone_lower"}
    assert all("rootLimit" in node["extras"] for node in jaw["nodes"] if node["name"].startswith("tooth_"))
    assert "The Database Center for Life Science" in jaw["asset"]["copyright"]


def test_simplified_teeth_open_their_own_shape():
    simplified = {key: value for key, value in SPECIMENS.items() if value.get("simplified")}
    assert set(simplified) == {f"fdi_{n}" for n in (11, 15, 21, 25, 31, 32, 34, 35, 37, 41, 42, 44, 45, 46, 47)}
    for key, value in simplified.items():
        number = key.split("_")[1]
        assert value["model"].endswith(f"tooth_{number}.glb") and value["mirror"] is False
        tree = gltf(PUBLIC / value["model"].lstrip("/"))
        assert "BodyParts3D" in tree["asset"]["copyright"]


def test_every_catalog_model_exists_and_only_wisdom_teeth_borrow():
    assert all((PUBLIC / value["model"].lstrip("/")).is_file() for value in SPECIMENS.values())
    borrowed = {key for key, value in SPECIMENS.items() if "reference model" in value["label"]}
    assert borrowed == {"fdi_18", "fdi_28", "fdi_38", "fdi_48"}
