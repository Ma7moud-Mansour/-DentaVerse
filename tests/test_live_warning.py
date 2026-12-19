"""EXTRA-WARNING-01, live-wired: the real tool-tip position (s["tool_position"]) drives
backend.warnings_engine.WarningTracker during actual hand-mode play, not just the offline
synthetic-scenario runner in tools/warning_study.py."""
import copy
import time

import pytest

from backend.engine import Engine
from backend.protocol import Message
from backend.storage import Store
from backend.warnings_engine import DANGER_ZONE
from tests.test_hand_control import frame, hand, send


@pytest.fixture
def engine():
    store = Store(":memory:")
    engine = Engine(store)
    send(engine, "select_tooth", {"tooth": 16})
    send(engine, "isolate")
    engine.worker_status("vision", True)
    frame(engine, [hand()])
    send(engine, "set_mode", {"mode": "hand"})
    send(engine, "hand_response", {"value": 1})
    send(engine, "tool", {"tool": "explorer"})
    yield engine
    store.close()


def place_tip(engine, x, y, z):
    engine.state["session"]["tool_position"] = {"x": x, "y": y, "z": z}
    engine._update_warning(engine.state["session"])


def test_warning_is_unavailable_without_an_instrument_selected(engine):
    send(engine, "tool", {"tool": "hand"})
    place_tip(engine, 0.7, 0.0, 0.0)
    assert engine.state["warning"]["available"] is False
    assert engine.state["warning"]["level"] == "safe"


def test_far_from_the_danger_zone_stays_safe(engine):
    place_tip(engine, 0.9, 0.9, 0.9)
    w = engine.state["warning"]
    assert w["available"] is True
    assert w["level"] == "safe"
    assert w["violation"] is False


def test_entering_the_danger_zone_reports_a_violation(engine):
    cx, cy, cz = DANGER_ZONE["center"]
    place_tip(engine, cx, cy, cz)
    w = engine.state["warning"]
    assert w["level"] == "violation"
    assert w["violation"] is True
    assert w["message"]


def test_switching_tool_resets_the_tracker_history(engine):
    cx, cy, cz = DANGER_ZONE["center"]
    place_tip(engine, cx, cy - 0.3, cz)
    key_before = engine._warning_key
    send(engine, "tool", {"tool": "probe"})
    place_tip(engine, cx, cy - 0.3, cz)
    assert engine._warning_key != key_before
    assert len(engine._warning_tracker.history) == 1


def test_pausing_hides_the_warning_until_resumed(engine):
    cx, cy, cz = DANGER_ZONE["center"]
    place_tip(engine, cx, cy, cz)
    assert engine.state["warning"]["available"] is True
    send(engine, "pause", {"reason": "manual"})
    place_tip(engine, cx, cy, cz)
    assert engine.state["warning"]["available"] is False
    assert engine.state["warning"]["level"] == "safe"


def test_warning_mode_can_be_set_from_the_browser_and_rejects_unknown_modes(engine):
    send(engine, "warning_mode", {"mode": "predictive"})
    assert engine.state["warning"]["mode"] == "predictive"
    with pytest.raises(ValueError):
        engine.apply(Message(source="ui", type="warning_mode", payload={"mode": "nonsense"},
                              session_id=engine.state["session"]["id"]))


def test_off_mode_never_surfaces_a_message_even_on_violation(engine):
    send(engine, "warning_mode", {"mode": "off"})
    cx, cy, cz = DANGER_ZONE["center"]
    place_tip(engine, cx, cy, cz)
    w = engine.state["warning"]
    assert w["message"] is None
