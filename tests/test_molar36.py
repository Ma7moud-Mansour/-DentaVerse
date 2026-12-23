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
