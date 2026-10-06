from threading import Event
from time import monotonic

from autonomy.evaluation import EvaluationEngine
from autonomy.goals import GoalManager
from autonomy.internal_loop import NiraInternalLoop
from autonomy.plan_executor import PlanExecutor
from autonomy.planning import PlanningEngine
from autonomy.recovery import RecoveryEngine

from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import RUNTIME_TICK


class NiraRuntime:
    """
    Nira's continuous internal heartbeat.

    The runtime coordinates recurring internal processing.
    Individual systems remain responsible for their own logic.
    """

    def __init__(
    self,
    events: EventBus,
    tick_interval: float = 0.1,
    planner: PlanningEngine | None = None,
    plan_executor: PlanExecutor | None = None,
    evaluation_engine: EvaluationEngine | None = None,
    recovery_engine: RecoveryEngine | None = None,
) -> None:
        self.events = events
        self.tick_interval = tick_interval

        self.goals = GoalManager()

        self.planner = planner
        self.plan_executor = plan_executor
        self.evaluation_engine = evaluation_engine
        self.recovery_engine = recovery_engine

        self.internal_loop = NiraInternalLoop(
            goals=self.goals,
            planner=self.planner,
            plan_executor=self.plan_executor,
            evaluation_engine=self.evaluation_engine,
            recovery_engine=self.recovery_engine,
)
        self._stop_event = Event()
        self._running = False

        self._tick_count = 0
        self._started_at: float | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def tick_count(self) -> int:
        return self._tick_count

    def start(self) -> None:
        """Start Nira's continuous internal loop."""

        if self._running:
            return

        self._running = True
        self._stop_event.clear()
        self._tick_count = 0
        self._started_at = monotonic()

        print("Runtime: STARTED")

        try:
            self._run_loop()

        except KeyboardInterrupt:
            print("Runtime: INTERRUPTED")

        finally:
            self._running = False
            print("Runtime: STOPPED")

    def _run_loop(self) -> None:
        """Continuously process Nira's internal cycles."""

        while not self._stop_event.is_set():
            self._tick()
            self._wait_for_next_tick()

    def _tick(self) -> None:
        """
        Execute one internal runtime cycle.

        Pending events are processed first.
        The runtime then announces that the cycle occurred.
        """

        self._tick_count += 1

        self.events.process_pending()

        self.events.publish(
            NiraEvent(
                name=RUNTIME_TICK,
                data={
                    "tick": self._tick_count,
                },
            )
        )

        self.internal_loop.run_cycle()

    def _wait_for_next_tick(self) -> None:
        """Wait before starting the next cycle."""

        self._stop_event.wait(
            self.tick_interval
        )

    def stop(self) -> None:
        """Request the runtime to stop."""

        if not self._running:
            return

        print("Runtime: STOPPING")
        self._stop_event.set()