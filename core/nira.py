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

from cognition.model import LanguageModel
from cognition.ollama import OllamaModel

from autonomy.action_resolver import ActionResolver
from autonomy.action_runner import ActionRunner
from autonomy.evaluation import EvaluationEngine
from autonomy.plan_executor import PlanExecutor
from autonomy.planning import PlanningEngine
from autonomy.recovery import RecoveryEngine

from tools.executor import ToolExecutor
from tools.registry import ToolRegistry

from tools.browser.browser import (
    BrowserController,
    BrowserOpenTool,
    BrowserSearchTool,
    BrowserNavigateTool,
    BrowserReadPageTool,
    BrowserClickTool,
    BrowserTypeTool,
    BrowserPressKeyTool,
    BrowserScrollTool,
    BrowserBackTool,
    BrowserForwardTool,
    BrowserNewTabTool,
    BrowserSwitchTabTool,
    BrowserListTabsTool,
    BrowserCloseTabTool,
)
from cognition.tool_selector import ToolSelector
from core.state.persistence import StateStore
class NiraCore:
    def __init__(
        self,
        model: LanguageModel | None = None,
    ) -> None:
        self.identity = NiraIdentity()
        self.events = EventBus()

        self.state_store = StateStore()
        self.state = NiraState()

        saved_state = self.state_store.load()
        if saved_state is not None:
            self.state.restore(saved_state)

        self.state_manager = NiraStateManager(
            self.state,
            self.events,
        )
        self.events.subscribe(
            "state.changed",
            self._persist_state,
        )

        # AI model
        self.model = model or OllamaModel()

        # Planning
        self.planner = PlanningEngine(
            model=self.model,
        )

        # Tool system
        self.tool_registry = ToolRegistry()

        self.browser_controller = BrowserController()

        self.tool_registry.register(
            BrowserOpenTool(
                controller=self.browser_controller,
            )
        )

        self.tool_registry.register(
            BrowserSearchTool(
                controller=self.browser_controller,
            )
        )

        self.tool_registry.register(
            BrowserNavigateTool(
                controller=self.browser_controller,
            )
        )

        self.tool_registry.register(
            BrowserClickTool(
                controller=self.browser_controller,
            )
        )

        self.tool_registry.register(
            BrowserPressKeyTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserTypeTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserScrollTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserBackTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserForwardTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserNewTabTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserSwitchTabTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserListTabsTool(
                controller=self.browser_controller,
            )
        )
        self.tool_registry.register(
            BrowserCloseTabTool(
                controller=self.browser_controller,
            )
        )

        self.tool_executor = ToolExecutor(
            registry=self.tool_registry,
        )
        self.tool_selector = ToolSelector(
            model=self.model,
            registry=self.tool_registry,
        )

        self.action_resolver = ActionResolver(
            registry=self.tool_registry,
            tool_selector=self.tool_selector,
        )

        self.action_runner = ActionRunner(
            resolver=self.action_resolver,
            executor=self.tool_executor,
        )

        self.plan_executor = PlanExecutor(
            action_runner=self.action_runner,
        )

        # Evaluation
        self.evaluation_engine = EvaluationEngine()
        self.recovery_engine = RecoveryEngine(
            planner=self.planner,
 )

        # Runtime
        self.runtime = NiraRuntime(
            events=self.events,
            planner=self.planner,
            plan_executor=self.plan_executor,
            evaluation_engine=self.evaluation_engine,
            recovery_engine=self.recovery_engine,
    )
        self.tool_registry.register(
            BrowserReadPageTool(
                controller=self.browser_controller,
            )
        )

    def _persist_state(self, event: NiraEvent) -> None:
        self.state_store.save(self.state.snapshot())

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
        self.state_store.save(self.state.snapshot())

        self.events.publish(
            NiraEvent(name=NIRA_STOPPED)
        )


    
    def restore(self, snapshot: dict) -> None:
        """Restore supported fields from a saved state snapshot."""
        from datetime import datetime

        self.current_task = snapshot.get("current_task")
        self.current_focus = snapshot.get("current_focus")

        # Never restore a transient listening/speaking state after a crash.
        self.mode = "idle"
        self.is_listening = False
        self.is_speaking = False

        last_interaction = snapshot.get("last_interaction")
        self.last_interaction = (
            datetime.fromisoformat(last_interaction)
            if last_interaction
            else None
        )
