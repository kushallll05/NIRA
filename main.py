from core.events.event import NiraEvent
from core.events.types import (
    LISTENING_STARTED,
    LISTENING_STOPPED,
    STATE_CHANGED,
)
from core.nira import NiraCore


def handle_state_changed(event: NiraEvent) -> None:
    print("\n[STATE CHANGED]")
    print(f"Previous: {event.data['previous']['mode']}")
    print(f"Current:  {event.data['current']['mode']}")


def main() -> None:
    nira = NiraCore()

    nira.events.subscribe(
        STATE_CHANGED,
        handle_state_changed,
    )

    print(f"Initial mode: {nira.state.mode}")

    nira.events.publish(
        NiraEvent(name=LISTENING_STARTED)
    )

    print(f"Current mode: {nira.state.mode}")

    nira.events.publish(
        NiraEvent(name=LISTENING_STOPPED)
    )

    print(f"Current mode: {nira.state.mode}")


if __name__ == "__main__":
    main()