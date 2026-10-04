from collections.abc import Callable

from core.events.event import NiraEvent


EventHandler = Callable[[NiraEvent], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = {}

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        self._handlers.setdefault(event_name, []).append(handler)

    def publish(self, event: NiraEvent) -> None:
        handlers = self._handlers.get(event.name, [])

        for handler in handlers:
            handler(event)