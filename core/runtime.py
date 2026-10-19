
from threading import Event
from time import monotonic
from threading import Event, Thread, current_thread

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
        if tick_interval <= 0:
            raise ValueError("tick_interval must be greater than zero.")

        self.events = events
        self.tick_interval = tick_interval
        self._thread: Thread | None = None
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
            events=self.events,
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

    @property
    def uptime(self) -> float:
        if self._started_at is None:
            return 0.0

        return max(0.0, monotonic() - self._started_at)

    def start(self) -> None:
        """Start the runtime in a background thread."""
        if self._running:
            return

        self._running = True
        self._stop_event.clear()
        self._tick_count = 0
        self._started_at = monotonic()

        self._thread = Thread(
            target=self._run_loop_safe,
            name="NiraRuntime",
            daemon=True,
        )
        self._thread.start()
        print("Runtime: STARTED")

    def _run_loop_safe(self) -> None:
        try:
            self._run_loop()
        except Exception as exc:
            print(f"Runtime error: {exc}")
        finally:
            self._running = False
            self._started_at = None
            print("Runtime: STOPPED")
    def _run_loop(self) -> None:
        """Continuously process Nira's internal cycles."""

        while not self._stop_event.is_set():
            self._tick()

            if not self._stop_event.is_set():
                self._wait_for_next_tick()

    def _tick(self) -> None:
        """
        Process queued events, publish a runtime tick,
        and execute one internal autonomy cycle.
        """

        self._tick_count += 1

        self.events.process_pending()

        self.events.publish(
            NiraEvent(
                name=RUNTIME_TICK,
                data={"tick": self._tick_count},
            )
        )

        self.internal_loop.run_cycle()

    def _wait_for_next_tick(self) -> None:
        """Wait interruptibly before the next cycle."""

        self._stop_event.wait(self.tick_interval)

    def stop(self) -> None:
        """Request runtime shutdown and wait for its thread."""
        self._stop_event.set()

        thread = self._thread
        if thread is not None and thread is not current_thread():
            thread.join(timeout=5)

        self._thread = None
