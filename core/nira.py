from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import NIRA_STARTED, NIRA_STOPPED, NIRA_STOPPING
from core.identity.identity import NiraIdentity
from core.runtime import NiraRuntime
from core.state.state import NiraState
from core.state.manager import NiraStateManager


class NiraCore:
    def __init__(self) -> None:
        self.identity = NiraIdentity()
        self.state = NiraState()
        self.events = EventBus()

        self.state_manager = NiraStateManager(
            self.state,
            self.events,
        )

        self.runtime = NiraRuntime()

    def start(self) -> None:
        self.state.update_interaction()

        self.events.publish(
            NiraEvent(
                name=NIRA_STARTED,
                data={
                    "version": self.identity.version,
                },
            )
        )

        self.runtime.start(max_ticks=5)

    def stop(self) -> None:
        self.events.publish(
            NiraEvent(name=NIRA_STOPPING)
        )

        self.runtime.stop()

        self.events.publish(
            NiraEvent(name=NIRA_STOPPED)
        )