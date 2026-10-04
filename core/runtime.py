from threading import Event


class NiraRuntime:
    def __init__(self, tick_interval: float = 0.1) -> None:
        self.tick_interval = tick_interval
        self._stop_event = Event()
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self, max_ticks: int | None = None) -> None:
        if self._running:
            return

        self._running = True
        self._stop_event.clear()

        print("Runtime: STARTED")

        try:
            self._run_loop(max_ticks)
        finally:
            self._running = False
            print("Runtime: STOPPED")

    def _run_loop(self, max_ticks: int | None = None) -> None:
        tick_count = 0

        while not self._stop_event.is_set():
            self._tick()

            tick_count += 1

            if max_ticks is not None and tick_count >= max_ticks:
                break

            self._stop_event.wait(self.tick_interval)

    def _tick(self) -> None:
        pass

    def stop(self) -> None:
        if not self._running:
            return

        print("Runtime: STOPPING")
        self._stop_event.set()