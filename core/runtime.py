
from threading import Event, Thread, current_thread, Lock
from time import monotonic
from typing import Any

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

    Heartbeat processing and autonomous execution run independently.
    """

    def __init__(
        self,
        events: EventBus,
        tick_interval: float = 0.1,
        planner: PlanningEngine | None = None,
        plan_executor: PlanExecutor | None = None,
        evaluation_engine: EvaluationEngine | None = None,
        recovery_engine: RecoveryEngine | None = None,
        initiative_engine: Any = None,
        experience_journal: Any = None,
    ) -> None:
        if tick_interval <= 0:
            raise ValueError("tick_interval must be greater than zero.")

        self.events = events
        self.tick_interval = tick_interval

        self.goals = GoalManager()

        self.planner = planner
        self.plan_executor = plan_executor
        self.evaluation_engine = evaluation_engine
        self.recovery_engine = recovery_engine
        self.initiative_engine = initiative_engine
        self.experience_journal = experience_journal

        self.internal_loop = NiraInternalLoop(
            goals=self.goals,
            planner=self.planner,
            plan_executor=self.plan_executor,
            evaluation_engine=self.evaluation_engine,
            recovery_engine=self.recovery_engine,
            initiative_engine=self.initiative_engine,
            experience_journal=self.experience_journal,
            events=self.events,
        )

        self._stop_event = Event()
        self._running = False
        self._tick_count = 0
        self._started_at: float | None = None

        self._thread: Thread | None = None
        self._autonomy_thread: Thread | None = None

        self._autonomy_lock = Lock()
        self._next_autonomy_time = 0.0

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

    @property
    def is_autonomy_running(self) -> bool:
        with self._autonomy_lock:
            return (
                self._autonomy_thread is not None
                and self._autonomy_thread.is_alive()
            )

    def start(self) -> None:
        """Start the heartbeat runtime."""
        if self._running:
            return

        self._running = True
        self._stop_event.clear()
        self._tick_count = 0
        self._started_at = monotonic()
        self._next_autonomy_time = 0.0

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
            print(f"Runtime error: {exc}", flush=True)

        finally:
            self._running = False
            self._started_at = None
            print("Runtime: STOPPED", flush=True)

    def _run_loop(self) -> None:
        """Keep heartbeat processing independent of autonomy."""

        while not self._stop_event.is_set():
            self._tick()

            if not self._stop_event.is_set():
                self._wait_for_next_tick()

    def _tick(self) -> None:
        """Publish heartbeat and schedule autonomous work."""

        self._tick_count += 1

        try:
            self.events.process_pending()

            self.events.publish(
                NiraEvent(
                    name=RUNTIME_TICK,
                    data={"tick": self._tick_count},
                )
            )

        except Exception as exc:
            print(
                f"[Runtime] Event processing error: {exc}",
                flush=True,
            )

        self._start_autonomy_worker()

    def _start_autonomy_worker(self) -> None:
        """Start one autonomous cycle if the previous cycle has finished."""

        if self._stop_event.is_set():
            return

        if monotonic() < self._next_autonomy_time:
            return

        with self._autonomy_lock:
            if self._autonomy_thread is not None:
                if self._autonomy_thread.is_alive():
                    return

            worker = Thread(
                target=self._run_autonomy_cycle,
                name="NiraAutonomy",
                daemon=True,
            )

            self._autonomy_thread = worker
            worker.start()

    def _run_autonomy_cycle(self) -> None:
        """Run autonomy separately from heartbeat processing."""

        try:
            if self._stop_event.is_set():
                return

            self.internal_loop.run_cycle()

            # Allow the next cycle to start on a later heartbeat.
            self._next_autonomy_time = monotonic()

        except Exception as exc:
            print(
                f"[Nira Autonomy] Cycle failed: {exc}",
                flush=True,
            )

            # Avoid repeatedly sending a failing goal to the model.
            self._next_autonomy_time = monotonic() + 2.0

    def _wait_for_next_tick(self) -> None:
        self._stop_event.wait(self.tick_interval)

    def stop(self) -> None:
        """Request shutdown and wait for runtime workers."""

        self._stop_event.set()

        runtime_thread = self._thread

        if (
            runtime_thread is not None
            and runtime_thread is not current_thread()
        ):
            runtime_thread.join(timeout=5)

        with self._autonomy_lock:
            autonomy_thread = self._autonomy_thread

        if (
            autonomy_thread is not None
            and autonomy_thread is not current_thread()
        ):
            autonomy_thread.join(timeout=5)

            if autonomy_thread.is_alive():
                print(
                    "[Runtime] Autonomy worker is still finishing.",
                    flush=True,
                )

        self._thread = None
        self._running = False
