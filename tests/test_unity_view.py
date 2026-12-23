from backend.app import unity_view
from backend.engine import Engine
from backend.storage import Store
from backend.specimens import SPECIMENS


def test_unity_projection_only_shares_visible_geometry():
    store = Store(":memory:")
    try:
        state = Engine(store, phone_gate=False).state
        assert unity_view(state) == {"visible": False}
        for tooth in SPECIMENS:
            state["session"].update(screen="workbench", isolated=True, selected_tooth=tooth)
            view = unity_view(state)
            assert set(view) == {"visible", "model", "mirror", "label", "pitch", "yaw", "roll", "zoom", "layer"}
            assert view["visible"] and "/" not in view["model"]
            state["session"]["layer"] = "pulp"
            assert unity_view(state)["layer"] == ("pulp" if tooth == "fdi_36" else "surface")
            if tooth == "fdi_36":
                assert view["model"] == "Tooth_36" and not view["mirror"]
        state["gate"]["enabled"] = True
        assert not unity_view(state)["visible"]
        state["identity_source"] = "face"
        assert unity_view(state)["visible"]
        for key in ("locked", "pending_identity"):
            state[key] = {"id": "private"}
            assert unity_view(state) == {"visible": False}
            state[key] = None
        state["session"]["paused"] = True
        assert not unity_view(state)["visible"]
    finally:
        store.close()
