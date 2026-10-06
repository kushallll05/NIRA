from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import (
    NIRA_STARTED,
    NIRA_STOPPED,
    NIRA_STOPPING,
)
from core.identity.identity import NiraIdentity
from core.runtime import NiraRuntime
from core.state.state import NiraState
from core.state.manager import NiraStateManager

from cognition.ollama import OllamaModel
from autonomy.planning import PlanningEngine
from cognition.model import LanguageModel


class NiraCore:
    def __init__(
    self,
    model: LanguageModel | None = None,
    ) -> None:
        self.identity = NiraIdentity()
        self.state = NiraState()
        self.events = EventBus()

        self.state_manager = NiraStateManager(
            self.state,
            self.events,
        )

        self.model = model or OllamaModel()

        self.planner = PlanningEngine(
            model=self.model,
        )

        self.runtime = NiraRuntime(
            events=self.events,
            planner=self.planner,
        )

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

        self.runtime.start()

    def stop(self) -> None:
        self.events.publish(
            NiraEvent(name=NIRA_STOPPING)
        )

        self.runtime.stop()

        self.events.publish(
            NiraEvent(name=NIRA_STOPPED)
        )