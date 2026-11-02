import time
from threading import Thread

from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import RUNTIME_TICK
from core.runtime import NiraRuntime


def test_runtime_processes_cycles() -> None:
    events = EventBus()
    runtime = NiraRuntime(
        events=events,
        tick_interval=0.01,
    )

    received_ticks: list[int] = []

    def handle_runtime_tick(event: NiraEvent) -> None:
        received_ticks.append(event.data["tick"])

    events.subscribe(
        RUNTIME_TICK,
        handle_runtime_tick,
    )

    runtime_thread = Thread(
        target=runtime.start,
        daemon=True,
    )

    runtime_thread.start()

    time.sleep(0.05)

    runtime.stop()
    runtime_thread.join(timeout=1)

    assert not runtime.is_running
    assert runtime.tick_count > 0
    assert len(received_ticks) > 0



def test_runtime_drives_internal_loop() -> None:
    events = EventBus()

    runtime = NiraRuntime(
        events=events,
        tick_interval=0.01,
    )

    runtime_thread = Thread(
        target=runtime.start,
        daemon=True,
    )

    runtime_thread.start()

    deadline = time.monotonic() + 2.0

    while (
        runtime.internal_loop.cycle_count < 1
        and time.monotonic() < deadline
    ):
        time.sleep(0.01)

    runtime.stop()
    runtime_thread.join(timeout=1)

    assert not runtime.is_running
    assert runtime.tick_count > 0
    assert runtime.internal_loop.cycle_count >= 1
