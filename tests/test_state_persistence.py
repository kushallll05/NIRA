
from core.state.persistence import StateStore
from core.state.state import NiraState


def test_state_store_saves_and_loads(tmp_path):
    store = StateStore(str(tmp_path / "nira.db"))
    state = NiraState(
        current_task="Build Nira",
        current_focus="Persistence",
    )
    state.update_interaction()

    store.save(state.snapshot())
    restored = store.load()

    assert restored is not None
    assert restored["current_task"] == "Build Nira"
    assert restored["current_focus"] == "Persistence"


def test_state_store_returns_none_when_empty(tmp_path):
    store = StateStore(str(tmp_path / "nira.db"))

    assert store.load() is None


def test_state_restore_resets_transient_modes():
    state = NiraState()

    state.restore({
        "current_task": "Build Nira",
        "current_focus": "Persistence",
        "mode": "speaking",
        "is_listening": True,
        "is_speaking": True,
        "last_interaction": None,
    })

    assert state.current_task == "Build Nira"
    assert state.current_focus == "Persistence"
    assert state.mode == "idle"
    assert state.is_listening is False
    assert state.is_speaking is False


def test_state_store_overwrites_previous_snapshot(tmp_path):
    store = StateStore(str(tmp_path / "nira.db"))

    store.save({"current_task": "First task"})
    store.save({"current_task": "Second task"})

    assert store.load()["current_task"] == "Second task"
