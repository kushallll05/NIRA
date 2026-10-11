
from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import STATE_CHANGED
from core.state.persistence import StateStore
from core.state.state import NiraState
from core.state.manager import NiraStateManager


def test_state_changed_event_persists_snapshot(tmp_path):
    store = StateStore(str(tmp_path / "nira.db"))
    events = EventBus()
    state = NiraState()

    manager = NiraStateManager(state, events)

    events.subscribe(
        STATE_CHANGED,
        lambda event: store.save(state.snapshot()),
    )

    events.publish(
        NiraEvent(name="voice.listening_started")
    )

    saved = store.load()

    assert saved is not None
    assert saved["mode"] == "listening"
    assert saved["is_listening"] is True
    assert saved["is_speaking"] is False
