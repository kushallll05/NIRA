import sys
from typing import Any

from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import (
    NIRA_STARTED,
    NIRA_STOPPED,
    NIRA_STOPPING,
    SPEECH_RECEIVED,
    VOICE_AUTH_FAILED,
    VOICE_AUTH_VERIFIED,
    VOICE_PROFILE_ENROLLED,
)
from core.identity.identity import NiraIdentity
from core.runtime import NiraRuntime
from core.state.state import NiraState, VALID_INTERACTION_MODES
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
from tools.desktop import (
    DesktopController,
    DesktopLaunchAppTool,
    DesktopSwitchAppTool,
    DesktopCloseAppTool,
    DesktopListAppsTool,
    DesktopWindowStateTool,
    DesktopPressHotkeyTool,
    DesktopTypeTextTool,
    DesktopMouseClickTool,
    DesktopMouseMoveTool,
)
from tools.files import (
    FileController,
    FileReadTextTool,
    FileWriteTextTool,
    FileAppendTextTool,
    FileListDirectoryTool,
    FileInfoTool,
    FileDeleteTool,
    FileReadDocumentTool,
)
from security.authentication import AuthSession, SpeakerVerifier
from security.vault import SecureVault
from tools.vault import (
    VaultStoreSecretTool,
    VaultGetSecretTool,
    VaultListSecretsTool,
    VaultDeleteSecretTool,
    VaultUnlockTool,
    VaultLockTool,
    VaultStatusTool,
)
from cognition.tool_selector import ToolSelector
from core.state.persistence import StateStore

import os
from pathlib import Path

from cognition.model_manager import ModelManager
from cognition.openai_model import OpenAIModel
from cognition.engine import CognitiveEngine
from conversation.manager import ConversationManager
from memory.manager import MemoryManager
from memory.store import MemoryStore
from memory.formation import MemoryFormation
from guardian.watchdog import NiraGuardian
from tools.hash_tool import GenerateHashTool
from learning.web import KnowledgeBase, WebLearner
from tools.learning import (
    WebResearchTool as LearningWebResearchTool,
    QueryKnowledgeTool,
    RecheckKnowledgeTool,
)
from perception import CameraPerception, PerceptionPermissionGate, ScreenPerception, VisionConnector
from tools.perception import (
    PerceptionAnalyzeCameraTool,
    PerceptionCaptureCameraTool,
    PerceptionCaptureScreenTool,
    PerceptionGrantAccessTool,
    PerceptionReadScreenTool,
    PerceptionRevokeAccessTool,
    PerceptionStatusTool,
)
from tools.web import (
    WebCompareSourcesTool,
    WebExtractContentTool,
    WebFindInformationTool,
    WebGetPageMetadataTool,
    WebOpenUrlTool,
    WebResearchTool as DedicatedWebResearchTool,
    WebSearchTool,
)
from web.browser_fallback import BrowserFallbackFetcher
from web.content_extractor import ContentExtractor
from web.page_fetcher import PageFetcher
from web.research_engine import WebResearchEngine
from web.search_engine import WebSearchEngine
from threading import Condition, local
from core.paths import get_app_dir, get_bundle_dir, get_data_dir, resolve_resource
from guardian.os_watchdog import WindowsWatchdogManager
from security.authentication.windows_hello import WindowsHelloAuthenticator
from tools.communication import (
    CommDraftMessageTool,
    CommExtractActionItemsTool,
    CommFetchRecentEmailsTool,
    CommListDraftsTool,
    CommOpenInVSCodeTool,
    CommRewriteTextTool,
    CommSendEmailTool,
    CommSendPlatformMessageTool,
    CommunicationController,
    ExternalConnectorManager,
)


class NiraCore:
    @staticmethod
    def _load_dotenv_if_present() -> None:
        """Load variables from .env into os.environ if not already set."""
        env_paths = [
            Path(".env"),
            get_app_dir() / ".env",
            get_data_dir().parent / ".env",
            get_bundle_dir() / ".env",
            Path(__file__).resolve().parent.parent / ".env",
        ]
        for p in env_paths:
            if p.is_file():
                try:
                    for line in p.read_text(encoding="utf-8").splitlines():
                        line = line.strip()
                        if not line or line.startswith("#") or "=" not in line:
                            continue
                        k, v = line.split("=", 1)
                        k = k.strip()
                        v = v.strip().strip("'\"")
                        if k and k not in os.environ:
                            os.environ[k] = v
                except Exception:
                    pass
                break

    def __init__(
        self,
        model: LanguageModel | None = None,
        memory_store: MemoryStore | None = None,
        safe_mode: bool | None = None,
    ) -> None:
        self._load_dotenv_if_present()
        if safe_mode is None:
            safe_mode = (
                "--safe-mode" in sys.argv
                or os.getenv("NIRA_SAFE_MODE", "").strip().lower() in {"1", "true", "yes", "on"}
            )
        self.safe_mode = bool(safe_mode)
        self.identity = NiraIdentity()
        self.events = EventBus()
        self.vault = SecureVault(events=self.events)
        self.speaker_verifier = SpeakerVerifier()
        self.windows_hello = WindowsHelloAuthenticator()
        self.os_watchdog = WindowsWatchdogManager()
        self.voice_auth_session = AuthSession(
            authenticator=self.vault.authenticator,
            ttl_seconds=300.0,
        )
        self._voice_turn_local = local()
        self._unauthenticated_voice_goals: dict[str, str] = {}
        self._execution_condition = Condition()
        self._execution_results: dict[str, dict] = {}

        self.events.subscribe(
            "autonomy.execution_completed",
            self._handle_execution_completed,
        )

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

        # AI model configuration
        if model is not None:
            # Preserve dependency injection for tests and custom models.
            self.model = model
        else:
            mode = os.getenv("NIRA_MODEL_MODE", "local").strip().lower()
            fallback_enabled = (
                os.getenv("NIRA_MODEL_FALLBACK", "true").strip().lower()
                in {"1", "true", "yes", "on"}
            )

            local_model = OllamaModel(
                model_name="nchapman/dolphin3.0-llama3:3b"
            )

            fallback_model = OllamaModel(
                model_name="qwen2.5:3b"
            )

            external_model = None
            if os.getenv("OPENAI_API_KEY"):
                external_model = OpenAIModel()

            vision_model_name = os.getenv("NIRA_VISION_MODEL", "").strip()
            vision_model = (
                OllamaModel(model_name=vision_model_name, vision_capable=True)
                if vision_model_name
                else None
            )

            self.model = ModelManager(
                local_model=local_model,
                external_model=external_model,
                mode=mode,
                fallback_enabled=fallback_enabled,
                fallback_model=fallback_model,
                vision_model=vision_model,
            )

        # Memory and Conversation
        self.memory_store = memory_store or MemoryStore()
        self.memory = MemoryManager(store=self.memory_store)
        self.memory_formation = MemoryFormation(memory=self.memory)
        self.conversation = ConversationManager()
        # Web Learning & Knowledge Base
        self.knowledge_base = KnowledgeBase()
        self.web_learner = WebLearner(
            knowledge_base=self.knowledge_base,
            events=self.events,
        )

        # Browser controller
        self.browser_controller = BrowserController()

        # Web Intelligence Subsystem
        self.web_search_engine = WebSearchEngine(
            vault=self.vault,
            browser_controller=self.browser_controller,
        )
        self.web_page_fetcher = PageFetcher()
        self.web_content_extractor = ContentExtractor()
        self.web_browser_fallback = BrowserFallbackFetcher(
            browser_controller=self.browser_controller,
        )
        self.web_research_engine = WebResearchEngine(
            search_engine=self.web_search_engine,
            page_fetcher=self.web_page_fetcher,
            content_extractor=self.web_content_extractor,
            browser_fallback=None,  # Never hijack visible Chrome during background web research
        )

        self.cognitive_engine = CognitiveEngine(
            model=self.model,
            conversation=self.conversation,
            memory=self.memory,
            memory_formation=self.memory_formation,
            vault=self.vault,
            web_learner=self.web_learner,
            knowledge_base=self.knowledge_base,
            research_engine=self.web_research_engine,
        )

        # Planning
        self.planner = PlanningEngine(
            model=self.model,
        )

        # Tool system
        self.tool_registry = ToolRegistry()
        self.tool_registry.register(GenerateHashTool())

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
        self.tool_registry.register(
            BrowserReadPageTool(
                controller=self.browser_controller,
            )
        )

        # Desktop automation tools
        self.desktop_controller = DesktopController()
        self.tool_registry.register(DesktopLaunchAppTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopSwitchAppTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopCloseAppTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopListAppsTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopWindowStateTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopPressHotkeyTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopTypeTextTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopMouseClickTool(controller=self.desktop_controller))
        self.tool_registry.register(DesktopMouseMoveTool(controller=self.desktop_controller))

        # File and document tools
        self.file_controller = FileController()
        self.tool_registry.register(FileReadTextTool(controller=self.file_controller))
        self.tool_registry.register(FileWriteTextTool(controller=self.file_controller))
        self.tool_registry.register(FileAppendTextTool(controller=self.file_controller))
        self.tool_registry.register(FileListDirectoryTool(controller=self.file_controller))
        self.tool_registry.register(FileInfoTool(controller=self.file_controller))
        self.tool_registry.register(FileDeleteTool(controller=self.file_controller))
        self.tool_registry.register(FileReadDocumentTool(controller=self.file_controller))

        # Secure Vault
        self.cognitive_engine.vault = self.vault
        self.tool_registry.register(VaultStoreSecretTool(vault=self.vault))
        self.tool_registry.register(VaultGetSecretTool(vault=self.vault))
        self.tool_registry.register(VaultListSecretsTool(vault=self.vault))
        self.tool_registry.register(VaultDeleteSecretTool(vault=self.vault))
        self.tool_registry.register(VaultUnlockTool(vault=self.vault))
        self.tool_registry.register(VaultLockTool(vault=self.vault))
        self.tool_registry.register(VaultStatusTool(vault=self.vault))

        # Web Learning & Knowledge Base Tools
        self.tool_registry.register(LearningWebResearchTool(learner=self.web_learner))
        self.tool_registry.register(QueryKnowledgeTool(knowledge_base=self.knowledge_base))
        self.tool_registry.register(RecheckKnowledgeTool(learner=self.web_learner))

        # Demonstration Learning & Experience (Phase 11B)
        from learning.demonstration.recorder import DemonstrationRecorder
        from learning.demonstration.extractor import WorkflowExtractor
        from learning.demonstration.storage import WorkflowStore
        from learning.demonstration.runner import WorkflowRunner
        from learning.experience.journal import ExperienceJournal
        from learning.experience.reflector import ExperienceReflector
        from tools.learning.tools import (
            RecordDemonstrationTool,
            ListWorkflowsTool,
            RunWorkflowTool,
            QueryExperienceTool,
        )

        self.demonstration_recorder = DemonstrationRecorder()
        self.workflow_extractor = WorkflowExtractor()
        self.workflow_store = WorkflowStore()
        self.experience_journal = ExperienceJournal()
        self.experience_reflector = ExperienceReflector(journal=self.experience_journal)

        # Web Intelligence Tools
        self.tool_registry.register(WebSearchTool(search_engine=self.web_search_engine))
        self.tool_registry.register(WebOpenUrlTool(page_fetcher=self.web_page_fetcher, content_extractor=self.web_content_extractor))
        self.tool_registry.register(WebExtractContentTool(content_extractor=self.web_content_extractor))
        self.tool_registry.register(DedicatedWebResearchTool(research_engine=self.web_research_engine))
        self.tool_registry.register(WebFindInformationTool(research_engine=self.web_research_engine))
        self.tool_registry.register(WebCompareSourcesTool(research_engine=self.web_research_engine, verifier=self.web_research_engine.verifier))
        self.tool_registry.register(WebGetPageMetadataTool(page_fetcher=self.web_page_fetcher, content_extractor=self.web_content_extractor))

        self.tool_executor = ToolExecutor(
            registry=self.tool_registry,
        )

        # Multimodal Perception & VLM Connector (Phase 12 / 17) — OFF by default until explicitly granted
        self.perception_gate = PerceptionPermissionGate(
            events=self.events,
            audit_logger=self.tool_executor.audit_logger,
        )
        self.vision_connector = VisionConnector(
            model=self.model,
            events=self.events,
        )
        self.screen_perception = ScreenPerception(
            permission_gate=self.perception_gate,
            vision_connector=self.vision_connector,
        )
        self.camera_perception = CameraPerception(
            permission_gate=self.perception_gate,
            vision_connector=self.vision_connector,
        )
        self.tool_registry.register(PerceptionStatusTool(permission_gate=self.perception_gate))
        self.tool_registry.register(PerceptionGrantAccessTool(permission_gate=self.perception_gate))
        self.tool_registry.register(PerceptionRevokeAccessTool(permission_gate=self.perception_gate))
        self.tool_registry.register(PerceptionCaptureScreenTool(screen=self.screen_perception))
        self.tool_registry.register(
            PerceptionReadScreenTool(
                screen=self.screen_perception,
                model=self.model,
                vision_connector=self.vision_connector,
            )
        )
        self.tool_registry.register(PerceptionCaptureCameraTool(camera=self.camera_perception))
        self.tool_registry.register(
            PerceptionAnalyzeCameraTool(
                camera=self.camera_perception,
                model=self.model,
                vision_connector=self.vision_connector,
            )
        )
        self.workflow_runner = WorkflowRunner(
            tool_executor=self.tool_executor,
            store=self.workflow_store,
        )
        self.tool_registry.register(RecordDemonstrationTool(recorder=self.demonstration_recorder))
        self.tool_registry.register(ListWorkflowsTool(store=self.workflow_store))
        self.tool_registry.register(RunWorkflowTool(runner=self.workflow_runner, store=self.workflow_store))
        self.tool_registry.register(QueryExperienceTool(reflector=self.experience_reflector))

        # Communication & Productivity Tools (Phase 20 / 26)
        self.communication_controller = CommunicationController(
            model=self.model,
            vault=self.vault,
        )
        self.external_connectors = ExternalConnectorManager(
            vault=self.vault,
            file_controller=self.file_controller,
        )
        self.tool_registry.register(CommDraftMessageTool(controller=self.communication_controller))
        self.tool_registry.register(CommListDraftsTool(controller=self.communication_controller))
        self.tool_registry.register(CommRewriteTextTool(controller=self.communication_controller))
        self.tool_registry.register(CommExtractActionItemsTool(controller=self.communication_controller))
        self.tool_registry.register(CommSendEmailTool(controller=self.communication_controller))
        self.tool_registry.register(CommSendPlatformMessageTool(connector=self.external_connectors))
        self.tool_registry.register(CommFetchRecentEmailsTool(connector=self.external_connectors))
        self.tool_registry.register(CommOpenInVSCodeTool(connector=self.external_connectors))
        self.memory_formation.enabled = (self.state.interaction_mode != "private")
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

        # Initiative Engine (Phase 10) — disabled in safe mode
        from autonomy.controller import AutonomyController, AutonomyLevel
        from autonomy.initiative.engine import InitiativeEngine

        autonomy_level = AutonomyLevel.MANUAL if self.safe_mode else AutonomyLevel.AUTONOMOUS
        self.autonomy_controller = AutonomyController(autonomy_level)
        self.initiative_engine = (
            None
            if self.safe_mode
            else InitiativeEngine(
                controller=self.autonomy_controller,
                events=self.events,
            )
        )

        # Runtime
        self.runtime = NiraRuntime(
            events=self.events,
            planner=self.planner,
            plan_executor=self.plan_executor,
            evaluation_engine=self.evaluation_engine,
            recovery_engine=self.recovery_engine,
            initiative_engine=self.initiative_engine,
            experience_journal=self.experience_journal,
        )

        self.guardian = NiraGuardian(
            runtime=self.runtime,
            events=self.events,
            safe_mode=self.safe_mode,
            safe_mode_reason="Started in safe mode" if self.safe_mode else "",
        )
        perm_file = resolve_resource("config/permissions.json")
        if perm_file.is_file():
            self.guardian.checker.register_baseline(perm_file)
        self.tool_executor.emergency_stop_check = lambda: self.guardian.emergency_stop_triggered
        self.tool_executor.safe_mode_check = lambda: self.guardian.safe_mode
        self.tool_executor.voice_auth_check = self._check_voice_auth
        self.tool_executor.events = self.events

        # Evolution Engine (Phase 14)
        from evolution.engine import EvolutionEngine

        self.evolution_engine = EvolutionEngine(
            evolution_guard=self.guardian.evolution_guard,
            update_manager=self.guardian.updater,
            model=self.model,
            safe_mode_check=lambda: self.guardian.safe_mode,
            emergency_stop_check=lambda: self.guardian.emergency_stop_triggered,
        )

    def _handle_execution_completed(self, event: NiraEvent) -> None:
        """Store execution results and notify waiting chat workers."""

        goal_id = event.data.get("goal_id")

        if not goal_id:
            return

        with self._execution_condition:
            self._execution_results[goal_id] = dict(event.data)
            self._execution_condition.notify_all()


    def wait_for_goal_execution(
        self,
        goal_id: str,
        timeout: float = 30.0,
    ) -> dict | None:
        """Wait for a specific goal's execution result."""

        with self._execution_condition:
            completed = self._execution_condition.wait_for(
                lambda: goal_id in self._execution_results,
                timeout=timeout,
            )

            if not completed:
                return None

            return self._execution_results.pop(goal_id)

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

        # Guardian must start before the runtime so it is already
        # subscribed to RUNTIME_TICK events when ticks begin arriving.
        self.guardian.start()
        self.runtime.start()

    def stop(self) -> None:
        self.events.publish(
            NiraEvent(name=NIRA_STOPPING)
        )

        # Stop Guardian first so it does not fire an emergency stop
        # during a normal, intentional shutdown.
        self.guardian.stop()
        self.runtime.stop()
        if (
            hasattr(self, "browser_controller")
            and self.browser_controller is not None
            and (
                getattr(self.browser_controller, "_browser", None) is not None
                or getattr(self.browser_controller, "_playwright", None) is not None
            )
        ):
            try:
                self.browser_controller.close()
            except Exception:
                pass
        self.perception_gate.revoke_all(reason="Nira shutdown")
        self.state_store.save(self.state.snapshot())

        self.events.publish(
            NiraEvent(name=NIRA_STOPPED)
        )

    def emergency_stop(self, reason: str = "Manual emergency stop.") -> None:
        self.guardian.emergency_stop(reason)
        self.perception_gate.revoke_all(reason=f"Emergency stop: {reason}")
        self.tool_executor.approval_manager.cancel_all_pending()

    def perception_status(self) -> dict:
        """Return active screen & camera perception grant status alongside VLM diagnostics."""
        status = self.perception_gate.status()
        status["vision"] = self.vision_connector.status()
        return status

    def vision_status(self, refresh: bool = False) -> dict:
        """Return diagnostics for the multimodal VLM Vision Connector."""
        return self.vision_connector.status(refresh=refresh)

    def guardian_status(self) -> dict:
        """
        Return a snapshot of the Guardian's current health status.

        Useful for the UI status bar and health dashboards.
        """
        return {
            "is_healthy": self.guardian.is_healthy,
            "emergency_stop_triggered": self.guardian.emergency_stop_triggered,
            "stop_reason": self.guardian.stop_reason,
            "safe_mode": self.guardian.safe_mode,
            "safe_mode_reason": self.guardian.safe_mode_reason,
            "seconds_since_heartbeat": (
                self.guardian._monitor.seconds_since_heartbeat
            ),
        }

    @property
    def ui_bridge(self):
        from ui.guardian_bridge import GuardianUIBridge
        return GuardianUIBridge(self)

    def get_security_dashboard(self) -> dict:
        return self.ui_bridge.get_security_dashboard()

    def get_pending_approvals(self):

        """Return approval requests awaiting a user decision."""
        from security.authorization.approval import ApprovalStatus

        requests = self.tool_executor.approval_manager._requests

        return [
            self.tool_executor.approval_manager.get(request_id)
            for request_id, request in requests.items()
            if request.status == ApprovalStatus.PENDING
        ]

    def _find_approval_plan(self, request_id: str):
        """Find the active plan step associated with an approval request."""
        runtime = getattr(self, "runtime", None)

        if runtime is None:
            return None, None, None

        goals = getattr(runtime, "goals", None)

        if goals is None:
            return None, None, None

        for goal in goals.list_goals():
            plan = goal.active_plan

            if plan is None:
                continue

            for step in plan.steps:
                if step.approval_request_id == request_id:
                    return goal, plan, step

        return None, None, None


    def approve_action(self, request_id: str):
        """Approve an action and resume its associated plan when available."""
        approval_manager = self.tool_executor.approval_manager

        approval_manager.decide(
            request_id,
            approved=True,
        )

        goal, plan, step = self._find_approval_plan(request_id)

        if plan is None:
            # Supports approvals created outside the autonomous planner.
            return self.tool_executor.execute_approved(request_id)

        execution_result = self.plan_executor.resume(plan)

        if execution_result.last_result is not None:
            return execution_result.last_result

        return execution_result


    def reject_action(self, request_id: str):
        """Reject an action and mark its associated plan step as failed."""
        result = self.tool_executor.approval_manager.decide(
            request_id,
            approved=False,
        )

        goal, plan, step = self._find_approval_plan(request_id)

        if step is not None:
            step.clear_approval_request()
            step.mark_failed()
            plan.status = "failed"

        return result

    def _respond_to_action(self, user_input: str, goal) -> str:
        """Generate a response from the actual autonomous execution result."""

        result = self.wait_for_goal_execution(
            goal.goal_id,
            timeout=60.0,
        )

        if result is None:
            response = (
                f"I'm still working on '{goal.title}'. "
                "I haven't received a verified result yet."
            )

        elif result.get("waiting_for_approval"):
            response = (
                f"'{goal.title}' needs your approval before I continue."
            )

        elif result.get("success"):
            result_data = result.get("result_data")
            if isinstance(result_data, dict) and "summary" in result_data:
                summary = result_data.get("summary", "")
                citations = result_data.get("citations", [])
                sources = result_data.get("sources", [])
                response = f"{summary}"
                if citations:
                    cite_lines = []
                    for idx, c in enumerate(citations[:5], 1):
                        if isinstance(c, dict):
                            cid = c.get("id", idx)
                            ctitle = c.get("title", "Source")
                            curl = c.get("url", "")
                            cite_lines.append(f"[{cid}] {ctitle} — {curl}")
                        else:
                            cite_lines.append(f"- {c}")
                    response += "\n\nSources:\n" + "\n".join(cite_lines)
                elif sources:
                    response += "\n\nSources:\n" + "\n".join(f"- {s}" for s in sources[:5])
            elif isinstance(result_data, dict) and "text" in result_data and "url" in result_data:
                # Direct URL reading response: generate grounded summary of the extracted page text!
                url = result_data.get("url", "")
                title = result_data.get("title", "") or url
                raw_text = result_data.get("text", "")
                summary = ""
                if getattr(self, "web_research_engine", None) and hasattr(self.web_research_engine, "summarizer"):
                    from web.models import ExtractedArticle
                    art = ExtractedArticle(url=url, title=title, text=raw_text)
                    try:
                        summary = self.web_research_engine.summarizer.summarize(
                            query=user_input,
                            articles=[art],
                        )
                    except Exception:
                        summary = ""
                if not summary:
                    summary = raw_text[:800] + "..." if len(raw_text) > 800 else raw_text
                response = f"I opened and read **{title}** ({url}):\n\n{summary}\n\nSources:\n[1] {title} — {url}"
            elif isinstance(result_data, dict) and "result" in result_data and isinstance(result_data["result"], str):
                response = result_data["result"]
            elif result.get("result_message"):
                response = result.get("result_message")
            else:
                response = f"Done. '{goal.title}' completed successfully."

        else:
            result_data = result.get("result_data")
            if (
                isinstance(result_data, dict)
                and result_data.get("authorization_status") == "voice_auth_failed"
            ) or goal.goal_id in self._unauthenticated_voice_goals:
                reason = self._unauthenticated_voice_goals.get(
                    goal.goal_id,
                    "Voice verification failed.",
                )
                response = (
                    f"Voice authentication failed ({reason}). "
                    "Protected actions are blocked until you verify your voice or use your PIN fallback."
                )
            else:
                failed_step = result.get("failed_step", "")
                if "research" in (goal.title or "").lower() or "search" in (goal.title or "").lower():
                    response = (
                        f"I couldn't complete '{goal.title}'. Live online research could not retrieve reliable sources. "
                        "Please check your internet connection or configure search API keys (such as BRAVE_API_KEY or TAVILY_API_KEY in .env) "
                        "for reliable online search."
                    )
                else:
                    response = f"I couldn't complete '{goal.title}'."
                    if failed_step:
                        response += f" The failed step was: {failed_step}"

        self.conversation.add_user_message(user_input)
        self.conversation.add_assistant_message(response)
        self.memory_formation.process(user_input)

        return response
    
    _MODE_COMMAND_PHRASES: dict[str, tuple[str, ...]] = {
        "silent": (
            "reply in text",
            "text only",
            "text-only",
            "don't speak",
            "dont speak",
            "do not speak",
            "silent mode",
            "mute voice",
        ),
        "dnd": (
            "do not disturb",
            "dnd mode",
        ),
        "private": (
            "private mode",
            "incognito mode",
        ),
        "voice": (
            "voice only",
            "voice-only",
            "speak again",
            "voice mode",
        ),
        "normal": (
            "normal mode",
            "default mode",
        ),
    }

    _MODE_CONFIRMATIONS: dict[str, str] = {
        "normal": "Switched to normal mode.",
        "silent": "Switched to silent mode. I will reply in text without speaking.",
        "voice": "Switched to voice mode. Spoken responses are enabled.",
        "dnd": "Switched to Do Not Disturb mode. Spoken interruptions are muted.",
        "private": "Switched to private mode. New memories will not be saved.",
    }

    def _try_handle_mode_command(self, user_input: str) -> str | None:
        """Handle explicit multimodal mode-switch phrases without calling the LLM."""
        normalized = " ".join(str(user_input or "").strip().lower().rstrip(".!?").split())
        if not normalized or len(normalized) > 64:
            return None

        for mode, phrases in self._MODE_COMMAND_PHRASES.items():
            if any(normalized == p or normalized.startswith(f"switch to {p}") or normalized.startswith(f"enable {p}") for p in phrases):
                self.set_interaction_mode(mode)
                reply = self._MODE_CONFIRMATIONS[mode]
                self.conversation.add_user_message(user_input)
                self.conversation.add_assistant_message(reply)
                self.events.publish(
                    NiraEvent(
                        name="conversation.user_message",
                        data={"content": user_input, "intent": "mode_switch", "requires_action": False},
                    )
                )
                self.events.publish(
                    NiraEvent(
                        name="conversation.assistant_message",
                        data={"content": reply, "intent": "mode_switch", "interaction_mode": mode},
                    )
                )
                return reply
        return None

    def chat(self, user_input: str) -> str:
        """
        Hold a conversation with Nira.

        Full pipeline per message:
        1. Classify intent (conversation vs action request).
        2. Publish user message event on the EventBus.
        3. If action intent detected, create an autonomous Goal so the
           internal_loop can build a plan and execute real-world tools.
        4. Generate the text response via the CognitiveEngine.
        5. Publish assistant message event (including which goal was created).
        6. Return the text response.
        """
        self.state.update_interaction()

        mode_reply = self._try_handle_mode_command(user_input)
        if mode_reply is not None:
            return mode_reply

        # 1. Classify intent BEFORE generating the response so we can
        #    include goal info in the event payload.
        intent = self.cognitive_engine.understand_intent(user_input)

        self.events.publish(
            NiraEvent(
                name="conversation.user_message",
                data={
                    "content": user_input,
                    "intent": intent.name,
                    "requires_action": intent.requires_action,
                },
            )
        )

        # 2. If the user wants Nira to DO something, create an autonomous
        #    goal BEFORE the LLM generates its reply.  The internal_loop
        #    will pick this goal up on its next tick and begin planning.
        created_goal = None
        if intent.requires_action:
            created_goal = self.add_goal(
                title=intent.goal_title,
                description=user_input,
                priority=7,
            )
            self.events.publish(
                NiraEvent(
                    name="autonomy.goal_created_from_chat",
                    data={
                        "goal_id": created_goal.goal_id,
                        "goal_title": created_goal.title,
                        "action_type": intent.action_type,
                        "target": intent.extracted_target,
                    },
                )
            )

        # 3. Generate the conversational response.
        response = self.cognitive_engine.respond(user_input)
        self.events.publish(
            NiraEvent(
                name="conversation.assistant_message",
                data={
                    "content": response,
                    "goal_id": (
                        created_goal.goal_id if created_goal else None
                    ),
                },
            )
        )
        return response

    def add_goal(
        self,
        title: str,
        description: str = "",
        priority: int = 5,
    ):
        """Add an autonomous goal to Nira's runtime."""
        return self.runtime.goals.add_goal(
            title=title,
            description=description,
            priority=priority,
        )

    def chat_stream(self, user_input: str, on_token) -> str:
        self.state.update_interaction()
        mode_reply = self._try_handle_mode_command(user_input)
        if mode_reply is not None:
            on_token(mode_reply)
            return mode_reply
        intent = self.cognitive_engine.understand_intent(user_input)

        self.events.publish(
            NiraEvent(
                name="conversation.user_message",
                data={
                    "content": user_input,
                    "intent": intent.name,
                    "requires_action": intent.requires_action,
                },
            )
        )

        created_goal = None
        if intent.requires_action:
            created_goal = self.add_goal(
                title=intent.goal_title,
                description=user_input,
                priority=7,
            )
            self.events.publish(
                NiraEvent(
                    name="autonomy.goal_created_from_chat",
                    data={
                        "goal_id": created_goal.goal_id,
                        "goal_title": created_goal.title,
                        "action_type": intent.action_type,
                        "target": intent.extracted_target,
                    },
                )
            )

        if created_goal is not None:
            response = self._respond_to_action(user_input, created_goal)
            on_token(response)
        else:
            response = self.cognitive_engine.respond_stream(
                user_input,
                on_token,
            )

        self.events.publish(
            NiraEvent(
                name="conversation.assistant_message",
                data={
                    "content": response,
                    "goal_id": created_goal.goal_id if created_goal else None,
                },
            )
        )

        return response

    # --- Multimodal Interaction Modes (Phase 20) ---

    def set_interaction_mode(self, mode: str) -> bool:
        """Switch Nira's interaction mode: normal, silent, voice, dnd, or private."""
        normalized = str(mode or "").strip().lower()
        if normalized not in VALID_INTERACTION_MODES:
            return False
        previous = self.state.snapshot()
        self.state.interaction_mode = normalized
        self.memory_formation.enabled = (normalized != "private")
        self.events.publish(
            NiraEvent(
                name="state.changed",
                data={"previous": previous, "current": self.state.snapshot()},
            )
        )
        return True

    def get_interaction_mode(self) -> str:
        """Return the active multimodal interaction mode."""
        return self.state.interaction_mode

    def should_speak(self) -> bool:
        """Return whether TTS voice output should play in the current mode."""
        return self.state.interaction_mode not in {"silent", "dnd"}

    # --- Initiative & Autonomy Controls (Phase 10) ---

    def set_autonomy_level(self, level: str, authenticated: bool = True) -> bool:
        """Set Nira's autonomy level: 'manual', 'assisted', 'autonomous', or 'full_initiative'."""
        return self.autonomy_controller.set_level(level, authenticated=authenticated)

    def get_autonomy_level(self) -> str:
        """Get the current active autonomy level name."""
        return self.autonomy_controller.level.value

    def get_pending_suggestions(self) -> list:
        """Get list of active proactive suggestions waiting for user response."""
        return self.initiative_engine.get_pending_suggestions()

    def accept_suggestion(self, suggestion_id: str):
        """Accept a proactive suggestion and schedule/execute its action."""
        return self.initiative_engine.accept_suggestion(suggestion_id, goal_manager=self.runtime.goals)

    def dismiss_suggestion(self, suggestion_id: str) -> bool:
        """Dismiss a proactive suggestion."""
        return self.initiative_engine.dismiss_suggestion(suggestion_id)

    def schedule_task(self, title: str, action: dict, **kwargs):
        """Schedule a proactive, delayed, or recurring task."""
        return self.initiative_engine.schedule_task(title, action, **kwargs)

    # --- Demonstration Learning & Experience (Phase 11B) ---

    def start_demonstration_recording(self, session_name: str = "Demonstration Session") -> bool:
        """Start recording user actions for demonstration learning."""
        return self.demonstration_recorder.start_recording(session_name)

    def record_demonstration_action(self, action_type: str, target: str = "", value: Any = None, **kwargs) -> Any:
        """Record an observed action during a demonstration session."""
        return self.demonstration_recorder.record_action(action_type, target=target, value=value, **kwargs)

    def stop_demonstration_and_save(
        self,
        title: str,
        description: str = "",
        trigger_phrases: list[str] | None = None,
        parameter_names: list[str] | None = None,
    ):
        """Stop recording, extract workflow, and save to workflow store."""
        actions = self.demonstration_recorder.stop_recording()
        if not actions:
            return None
        workflow = self.workflow_extractor.extract_workflow(
            actions=actions,
            title=title,
            description=description,
            trigger_phrases=trigger_phrases,
            parameter_names=parameter_names,
        )
        self.workflow_store.save_workflow(workflow)
        return workflow

    def list_workflows(self) -> list:
        """List all saved demonstration workflows."""
        return self.workflow_store.list_workflows()

    def run_workflow(self, identifier: str, parameters: dict | None = None):
        """Run a learned workflow with parameter adaptation."""
        wf = (
            self.workflow_store.get_workflow(identifier)
            or self.workflow_store.find_by_title(identifier)
            or self.workflow_store.find_by_trigger(identifier)
        )
        if wf is None:
            return None
        return self.workflow_runner.run_workflow(wf, parameters=parameters)

    def query_experience(self, topic: str) -> dict:
        """Query past experience and tool reliability reflections."""
        return self.experience_reflector.reflect_on_goal(topic)

    # --- Voice Identity & Speaker Verification (Phase 16) ---

    def _check_voice_auth(self) -> tuple[bool, str]:
        """Enforce biometric/PIN authentication on protected tools during unverified voice turns."""
        if self.voice_auth_session.is_authenticated:
            return True, ""

        local_reason = getattr(self._voice_turn_local, "unauth_reason", None)
        if local_reason:
            return False, str(local_reason)

        runtime = getattr(self, "runtime", None)
        internal_loop = getattr(runtime, "internal_loop", None)
        current_goal_id = getattr(internal_loop, "_current_executing_goal_id", None)
        if current_goal_id and current_goal_id in self._unauthenticated_voice_goals:
            return False, self._unauthenticated_voice_goals[current_goal_id]

        return True, ""

    def enroll_speaker_voice(
        self,
        samples,
        speaker_name: str = "primary",
        sample_rate: int = 16000,
    ):
        """Enroll the authorized user's voice profile separately from STT."""
        res = self.speaker_verifier.enroll(
            samples=samples,
            speaker_name=speaker_name,
            sample_rate=sample_rate,
        )
        if res.authenticated:
            self.events.publish(
                NiraEvent(
                    name=VOICE_PROFILE_ENROLLED,
                    data={
                        "speaker_name": self.speaker_verifier.profile.speaker_name
                        if self.speaker_verifier.profile
                        else speaker_name,
                        "sample_count": self.speaker_verifier.profile.sample_count
                        if self.speaker_verifier.profile
                        else 1,
                    },
                )
            )
        return res

    def verify_speaker_voice(self, audio: Any, sample_rate: int = 16000):
        """Verify an audio waveform against the enrolled biometric profile."""
        res = self.speaker_verifier.verify(audio, sample_rate=sample_rate)
        self.events.publish(
            NiraEvent(
                name=VOICE_AUTH_VERIFIED if res.authenticated else VOICE_AUTH_FAILED,
                data={
                    "authenticated": res.authenticated,
                    "confidence": res.confidence,
                    "adapted": res.adapted,
                    "locked_out": res.locked_out,
                    "reason": res.reason,
                },
            )
        )
        return res

    def unlock_voice_pin_fallback(self, pin: str) -> bool:
        """Unlock protected voice actions using the master PIN fallback."""
        if not self.vault.authenticator.is_initialized:
            return False
        if self.voice_auth_session.authenticate(pin):
            self.speaker_verifier.reset_lockout()
            self._unauthenticated_voice_goals.clear()
            self.events.publish(
                NiraEvent(
                    name=VOICE_AUTH_VERIFIED,
                    data={"authenticated": True, "method": "pin_fallback"},
                )
            )
            return True
        return False

    def authenticate_with_windows_hello(
        self,
        message: str = "Verify identity for NIRA protected action",
    ) -> dict[str, Any]:
        """Verify user presence via Windows Hello as an authenticated fallback."""
        result = self.windows_hello.verify(message=message)
        if result.success:
            self.voice_auth_session.grant_verified_session()
            self.speaker_verifier.reset_lockout()
            self._unauthenticated_voice_goals.clear()
            self.events.publish(
                NiraEvent(
                    name=VOICE_AUTH_VERIFIED,
                    data={"authenticated": True, "method": "windows_hello"},
                )
            )
        return {
            "success": result.success,
            "status": result.status,
            "reason": result.reason,
        }

    def os_watchdog_status(self) -> dict[str, Any]:
        """Return safe inspection data for the OS-level Guardian watchdog task."""
        preview = self.os_watchdog.register(dry_run=True)
        return {
            "task_name": preview.task_name,
            "supervisor_command": self.os_watchdog.supervisor_command_line(),
            "register_command": preview.command,
        }

    def clear_speaker_voice(self) -> bool:
        """Remove enrolled biometric speaker profile."""
        self._unauthenticated_voice_goals.clear()
        return self.speaker_verifier.clear_profile()

    def voice_identity_status(self) -> dict[str, Any]:
        """Return safe inspection snapshot of voice identity and PIN fallback status."""
        snap = self.speaker_verifier.status()
        snap["pin_fallback_available"] = bool(self.vault.authenticator.is_initialized)
        snap["pin_session_authenticated"] = bool(self.voice_auth_session.is_authenticated)
        snap["pin_session_remaining_seconds"] = (
            self.voice_auth_session.remaining_seconds
            if self.voice_auth_session.is_authenticated
            else 0.0
        )
        return snap

    def _execute_voice_turn(
        self,
        transcript: str,
        audio: Any = None,
        sample_rate: int = 16000,
        on_token=None,
    ) -> str:
        """Process transcribed voice speech with biometric verification and optional streaming."""
        self.state.update_interaction()
        clean_text = str(transcript or "").strip()
        if not clean_text:
            return ""

        voice_ok = True
        unauth_reason = ""
        if self.speaker_verifier.is_enrolled:
            if self.voice_auth_session.is_authenticated:
                self.voice_auth_session.touch()
                voice_ok = True
            elif audio is not None:
                ver_res = self.verify_speaker_voice(audio, sample_rate=sample_rate)
                voice_ok = ver_res.authenticated
                unauth_reason = ver_res.reason
            else:
                voice_ok = False
                unauth_reason = "No voice audio available for biometric verification."
                self.events.publish(
                    NiraEvent(
                        name=VOICE_AUTH_FAILED,
                        data={"authenticated": False, "confidence": 0.0, "reason": unauth_reason},
                    )
                )

        self.events.publish(
            NiraEvent(
                name=SPEECH_RECEIVED,
                data={"transcript": clean_text, "voice_authenticated": voice_ok},
            )
        )

        intent = self.cognitive_engine.understand_intent(clean_text)
        self.events.publish(
            NiraEvent(
                name="conversation.user_message",
                data={
                    "content": clean_text,
                    "intent": intent.name,
                    "requires_action": intent.requires_action,
                    "voice_authenticated": voice_ok,
                },
            )
        )

        self._voice_turn_local.unauth_reason = None if voice_ok else unauth_reason
        created_goal = None
        try:
            if intent.requires_action:
                created_goal = self.add_goal(
                    title=intent.goal_title,
                    description=clean_text,
                    priority=7,
                )
                if not voice_ok:
                    self._unauthenticated_voice_goals[created_goal.goal_id] = unauth_reason
                self.events.publish(
                    NiraEvent(
                        name="autonomy.goal_created_from_chat",
                        data={
                            "goal_id": created_goal.goal_id,
                            "goal_title": created_goal.title,
                            "action_type": intent.action_type,
                            "target": intent.extracted_target,
                        },
                    )
                )

            if created_goal is not None:
                response = self._respond_to_action(clean_text, created_goal)
                if on_token is not None:
                    on_token(response)
            elif on_token is not None:
                response = self.cognitive_engine.respond_stream(clean_text, on_token)
            else:
                response = self.cognitive_engine.respond(clean_text)
        finally:
            self._voice_turn_local.unauth_reason = None
            if created_goal is not None and voice_ok:
                self._unauthenticated_voice_goals.pop(created_goal.goal_id, None)

        self.events.publish(
            NiraEvent(
                name="conversation.assistant_message",
                data={
                    "content": response,
                    "goal_id": created_goal.goal_id if created_goal else None,
                },
            )
        )
        return response

    def process_voice_command(
        self,
        transcript: str,
        audio: Any = None,
        sample_rate: int = 16000,
    ) -> str:
        """Process transcribed voice speech with separate biometric speaker verification."""
        return self._execute_voice_turn(
            transcript,
            audio=audio,
            sample_rate=sample_rate,
            on_token=None,
        )

    def process_voice_command_stream(
        self,
        transcript: str,
        on_token,
        audio: Any = None,
        sample_rate: int = 16000,
    ) -> str:
        """Stream response tokens for transcribed voice speech with speaker verification."""
        return self._execute_voice_turn(
            transcript,
            audio=audio,
            sample_rate=sample_rate,
            on_token=on_token,
        )

