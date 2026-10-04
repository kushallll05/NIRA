from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import (
    ACTION_STARTED,
    LISTENING_STARTED,
    LISTENING_STOPPED,
    PROCESSING_STARTED,
    SPEAKING_STARTED,
    SPEAKING_STOPPED,
    STATE_CHANGED,
    THINKING_STARTED,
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

        self.events.subscribe(
            PROCESSING_STARTED,
            self._handle_processing_started,
        )

        self.events.subscribe(
            THINKING_STARTED,
            self._handle_thinking_started,
        )

        self.events.subscribe(
            ACTION_STARTED,
            self._handle_action_started,
        )

        self.events.subscribe(
            SPEAKING_STARTED,
            self._handle_speaking_started,
        )

        self.events.subscribe(
            SPEAKING_STOPPED,
            self._handle_speaking_stopped,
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

    def _handle_processing_started(
        self,
        event: NiraEvent,
    ) -> None:
        previous_state = self.state.snapshot()

        self.state.start_processing()
        self.state.update_interaction()

        self._publish_state_changed(previous_state)

    def _handle_thinking_started(
        self,
        event: NiraEvent,
    ) -> None:
        previous_state = self.state.snapshot()

        self.state.start_thinking()
        self.state.update_interaction()

        self._publish_state_changed(previous_state)

    def _handle_action_started(
        self,
        event: NiraEvent,
    ) -> None:
        previous_state = self.state.snapshot()

        self.state.start_acting()
        self.state.update_interaction()

        self._publish_state_changed(previous_state)

    def _handle_speaking_started(
        self,
        event: NiraEvent,
    ) -> None:
        previous_state = self.state.snapshot()

        self.state.start_speaking()
        self.state.update_interaction()

        self._publish_state_changed(previous_state)

    def _handle_speaking_stopped(
        self,
        event: NiraEvent,
    ) -> None:
        previous_state = self.state.snapshot()

        self.state.stop_speaking()
        self.state.update_interaction()

        self._publish_state_changed(previous_state)