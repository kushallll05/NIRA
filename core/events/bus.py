
from collections import deque
from collections.abc import Callable
from threading import Lock

from core.events.event import NiraEvent


EventHandler = Callable[[NiraEvent], None]


class EventBus:
    """Thread-safe event bus for Nira."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = {}
        self._pending_events: deque[NiraEvent] = deque()
        self._history: deque[NiraEvent] = deque(maxlen=100)
        self._lock = Lock()

    def subscribe(
        self,
        event_name: str,
        handler: EventHandler,
    ) -> None:
        with self._lock:
            self._handlers.setdefault(event_name, []).append(handler)

    def unsubscribe(
        self,
        event_name: str,
        handler: EventHandler,
    ) -> None:
        with self._lock:
            handlers = self._handlers.get(event_name)
            if handlers and handler in handlers:
                handlers.remove(handler)

    def publish(self, event: NiraEvent) -> None:
        with self._lock:
            self._history.append(event)
            handlers = tuple(self._handlers.get(event.name, ()))

        # Invoke handlers outside the lock to avoid deadlocks.
        for handler in handlers:
            handler(event)

    def enqueue(self, event: NiraEvent) -> None:
        with self._lock:
            self._pending_events.append(event)

    def process_pending(self) -> int:
        processed = 0

        while True:
            with self._lock:
                if not self._pending_events:
                    break

                event = self._pending_events.popleft()

            self.publish(event)
            processed += 1

        return processed

    @property
    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending_events)

    @property
    def history(self) -> tuple[NiraEvent, ...]:
        with self._lock:
            return tuple(self._history)
