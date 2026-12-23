from backend.context import content_for
from backend.engine import Engine
from backend.storage import Store


def test_lower_molar_guidance_follows_selected_specimen():
    store = Store(":memory:")
    try:
        state = Engine(store, phone_gate=False).state
        state["profile"]["level"] = "experienced"
        session = state["session"]
        session.update(selected_tooth="fdi_36", layer="surface")
        lesson = content_for(state)
        assert "FDI 36" in lesson["description"]
        assert "mesial and distal" in lesson["layer_text"]
        assert "three roots" not in lesson["layer_text"]
        session["layer"] = "pulp"
        assert "three canals" in content_for(state)["layer_text"]
        session.update(selected_tooth="molar_16", layer="surface")
        assert "three roots" in content_for(state)["layer_text"]
    finally:
        store.close()


def test_runtime_molar_keeps_cusp_heights_and_tissue_nodes():
    """Compare crown peaks to the supplied Phase_2_1 master in millimeters."""
    import json
    from pathlib import Path
    import struct

    from backend.specimens import SPECIMENS

    root = Path(__file__).resolve().parents[1] / "frontend" / "public"
    data = (root / SPECIMENS["fdi_36"]["model"].lstrip("/")).read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + length])
    nodes = {node["name"]: node for node in gltf["nodes"]}
    assert {name for name, node in nodes.items() if "mesh" in node} == {
        "T36_Enamel", "T36_Cementum", "T36_Dentin", "T36_Pulp",
    }
    enamel = gltf["meshes"][nodes["T36_Enamel"]["mesh"]]["primitives"][0]
    accessor = gltf["accessors"][enamel["attributes"]["POSITION"]]
    assert accessor["componentType"] == 5126 and accessor["type"] == "VEC3"
    view = gltf["bufferViews"][accessor["bufferView"]]
    start = 28 + length + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    stride = view.get("byteStride", 12)
    vertices = [struct.unpack_from("<fff", data, start + i * stride)
                for i in range(accessor["count"])]
    for cusp, height in {"MB": 7.120, "DB": 6.867, "D": 6.402, "ML": 7.500, "DL": 7.241}.items():
        x, _, z = nodes["T36_Cusp_" + cusp]["translation"]
        peak = max(vy for vx, vy, vz in vertices if (vx - x)**2 + (vz - z)**2 < .0007**2)
        assert abs(1000 * peak - height) < .01, cusp
