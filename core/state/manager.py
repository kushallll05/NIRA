from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import (
    LISTENING_STARTED,
    LISTENING_STOPPED,
    STATE_CHANGED,
)


class NiraStateManager:
    def __init__(self, state, events: EventBus) -> None:
        self.state = state
        self.events = events

        self.events.subscribe(
            LISTENING_STARTED,
            self._handle_listening_started,
        )

        self.events.subscribe(
            LISTENING_STOPPED,
            self._handle_listening_stopped,
        )

    def _publish_state_changed(
        self,
        previous_state: dict,
    ) -> None:
        self.events.publish(
            NiraEvent(
                name=STATE_CHANGED,
                data={
                    "previous": previous_state,
                    "current": self.state.snapshot(),
                },
            )
        )

    def _handle_listening_started(
        self,
        event: NiraEvent,
    ) -> None:
        previous_state = self.state.snapshot()

        self.state.start_listening()
        self.state.update_interaction()

        self._publish_state_changed(previous_state)

    def _handle_listening_stopped(
        self,
        event: NiraEvent,
    ) -> None:
        previous_state = self.state.snapshot()

        self.state.stop_listening()
        self.state.update_interaction()

        self._publish_state_changed(previous_state)