from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import NIRA_STARTED, NIRA_STOPPED, NIRA_STOPPING
from core.identity.identity import NiraIdentity
from core.state.state import NiraState


class NiraCore:
    def __init__(self) -> None:
        self.identity = NiraIdentity()
        self.state = NiraState()
        self.events = EventBus()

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

    def stop(self) -> None:
        self.events.publish(
            NiraEvent(name=NIRA_STOPPING)
        )

        self.events.publish(
            NiraEvent(name=NIRA_STOPPED)
        )