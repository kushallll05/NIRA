from collections import deque
from collections.abc import Callable

from core.events.event import NiraEvent

from collections import deque


EventHandler = Callable[[NiraEvent], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = {}
        self._pending_events: deque[NiraEvent] = deque()
        self._history: deque[NiraEvent] = deque(maxlen=100)

    def subscribe(
        self,
        event_name: str,
        handler: EventHandler,
    ) -> None:
        self._handlers.setdefault(event_name, []).append(handler)

    
    def publish(self, event: NiraEvent) -> None:
        self._history.append(event)

        handlers = tuple(self._handlers.get(event.name, ()))
        for handler in handlers:
            handler(event)


    def enqueue(self, event: NiraEvent) -> None:
        """
        Add an event to the runtime's pending event queue.
        """
        self._pending_events.append(event)

    def process_pending(self) -> int:
        """
        Process all events currently waiting in the queue.

        Returns the number of events processed.
        """
        processed = 0

        while self._pending_events:
            event = self._pending_events.popleft()
            self.publish(event)
            processed += 1

        return processed

    @property
    def pending_count(self) -> int:
        """Return the number of events waiting to be processed."""
        return len(self._pending_events)
    @property
    def history(self) -> tuple[NiraEvent, ...]:
        return tuple(self._history)