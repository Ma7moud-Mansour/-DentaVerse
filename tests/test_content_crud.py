"""Phase IV: CRUD content based on the context (level, layer). Overrides the built-in text
in backend/context.py when present, and falls back to it otherwise."""
import pytest

from backend.context import GUIDANCE, LAYERS
from test_phase3 import clock, engine, send  # noqa: F401 (fixtures)


def test_create_overrides_built_in_content(engine):
    assert engine.snapshot()["content"]["custom_content"] is False
    send(engine, "content_create", {"level": "beginner", "layer": "surface", "title": "Custom title", "body": "Custom body"})
    content = engine.snapshot()["content"]
    assert content["custom_content"] is True
    assert content["layer_title"] == "Custom title"
    assert content["layer_text"].startswith("Custom body")


def test_create_is_scoped_to_its_own_level_and_layer(engine):
    send(engine, "content_create", {"level": "beginner", "layer": "surface", "title": "Beginner surface", "body": "Text"})
    assert engine.snapshot()["content"]["custom_content"] is True
    # Switching layer: no override there, falls back to the built-in text.
    engine.state["session"]["layer"] = "enamel"
    assert engine.snapshot()["content"]["custom_content"] is False


def test_update_changes_an_existing_item(engine):
    send(engine, "content_create", {"level": "beginner", "layer": "surface", "title": "V1", "body": "Body V1"})
    item = engine.store.content_items()[0]
    send(engine, "content_update", {"id": item["id"], "title": "V2", "body": "Body V2"})
    content = engine.snapshot()["content"]
    assert content["layer_title"] == "V2"


def test_delete_restores_the_built_in_content(engine):
    send(engine, "content_create", {"level": "beginner", "layer": "surface", "title": "Temp", "body": "Temp body"})
    item = engine.store.content_items()[0]
    send(engine, "content_delete", {"id": item["id"]})
    content = engine.snapshot()["content"]
    assert content["custom_content"] is False
    assert content["layer_title"] == LAYERS["surface"][0]


@pytest.mark.parametrize("profile", ["DV-STUDENT-01", "DV-STUDENT-02", "DV-TEACHER-01"])
def test_saving_the_editable_text_unchanged_keeps_the_displayed_text(engine, profile):
    send(engine, "preview_profile", {"user_id": profile})
    before = engine.snapshot()
    content = before["content"]
    send(engine, "content_create", {"level": before["profile"]["level"], "layer": before["session"]["layer"],
                                    "title": content["layer_title"], "body": content["editable"]["body"]})
    assert engine.snapshot()["content"]["layer_text"] == content["layer_text"]


def test_rejects_unknown_context_and_missing_fields(engine):
    with pytest.raises(ValueError):
        send(engine, "content_create", {"level": "expert", "layer": "surface", "title": "x", "body": "y"})
    with pytest.raises(ValueError):
        send(engine, "content_create", {"level": "beginner", "layer": "surface", "title": "", "body": "y"})
    with pytest.raises(ValueError):
        send(engine, "content_update", {"id": 999, "title": "x", "body": "y"})


def test_every_guidance_level_and_layer_is_a_valid_context_key():
    assert set(GUIDANCE) == {"beginner", "experienced", "demonstrator"}
    assert set(LAYERS) == {"surface", "enamel", "dentin", "pulp"}


def test_content_history_records_create_update_and_delete(engine):
    send(engine, "content_create", {"level": "beginner", "layer": "surface", "title": "V1", "body": "Body V1"})
    item = engine.store.content_items()[0]
    send(engine, "content_update", {"id": item["id"], "title": "V2", "body": "Body V2"})
    send(engine, "content_delete", {"id": item["id"]})

    history = engine.store.content_history("beginner", "surface")
    assert [h["action"] for h in history] == ["delete", "update", "create"]  # most recent first
    assert history[0]["title"] == "V2"  # the delete logs the title that was deleted
    assert history[-1]["title"] == "V1"
