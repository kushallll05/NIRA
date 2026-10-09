
import json

import pytest

from core.state.persistence import StateStore
from core.state.state import NiraState


def test_state_store_round_trip(tmp_path):
    store = StateStore(str(tmp_path / "nira_memory.db"))

    state = NiraState()
    state.current_task = "Open browser"
    state.current_focus = "Google"
    state.update_interaction()

    store.save(state.snapshot())
    restored = store.load()

    assert restored is not None
    assert restored["current_task"] == "Open browser"
    assert restored["current_focus"] == "Google"
    assert restored["last_interaction"] == (
        state.last_interaction.isoformat()
    )


def test_state_restore_resets_transient_activity():
    state = NiraState()

    state.restore({
        "current_task": "Open browser",
        "current_focus": "Google",
        "mode": "speaking",
        "is_listening": True,
        "is_speaking": True,
    })

    assert state.current_task == "Open browser"
    assert state.current_focus == "Google"
    assert state.mode == "idle"
    assert state.is_listening is False
    assert state.is_speaking is False


def test_load_returns_none_when_no_state_exists(tmp_path):
    store = StateStore(str(tmp_path / "empty.db"))

    assert store.load() is None
