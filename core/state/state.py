from dataclasses import dataclass
from datetime import datetime

VALID_INTERACTION_MODES = ("normal", "silent", "voice", "dnd", "private")


@dataclass
class NiraState:
    current_task: str | None = None
    current_focus: str | None = None
    mode: str = "idle"
    interaction_mode: str = "normal"
    is_listening: bool = False
    is_speaking: bool = False
    last_interaction: datetime | None = None

    def start_listening(self) -> None:
        self.is_listening = True
        self.mode = "listening"

    def stop_listening(self) -> None:
        self.is_listening = False
        self.mode = "idle"

    def update_interaction(self) -> None:
        self.last_interaction = datetime.now().astimezone()

    def snapshot(self) -> dict:
        return {
            "current_task": self.current_task,
            "current_focus": self.current_focus,
            "mode": self.mode,
            "interaction_mode": self.interaction_mode,
            "is_listening": self.is_listening,
            "is_speaking": self.is_speaking,
            "last_interaction": (
                self.last_interaction.isoformat()
                if self.last_interaction
                else None
            ),
        }

    def start_processing(self) -> None:
        self.mode = "processing"

    def start_thinking(self) -> None:
        self.mode = "thinking"

    def start_acting(self) -> None:
        self.mode = "acting"

    def start_speaking(self) -> None:
        self.is_speaking = True
        self.mode = "speaking"

    def stop_speaking(self) -> None:
        self.is_speaking = False
        self.mode = "idle"

    
    def restore(self, snapshot: dict) -> None:
        """Restore persisted state without resuming transient activity."""
        if not isinstance(snapshot, dict):
            raise TypeError("snapshot must be a dictionary")

        current_task = snapshot.get("current_task")
        self.current_task = (
            current_task if isinstance(current_task, str) else None
        )

        current_focus = snapshot.get("current_focus")
        self.current_focus = (
            current_focus if isinstance(current_focus, str) else None
        )

        last_interaction = snapshot.get("last_interaction")
        if isinstance(last_interaction, str):
            try:
                self.last_interaction = datetime.fromisoformat(
                    last_interaction
                )
            except ValueError:
                self.last_interaction = None
        elif isinstance(last_interaction, datetime):
            self.last_interaction = last_interaction
        else:
            self.last_interaction = None

        interaction_mode = snapshot.get("interaction_mode", "normal")
        self.interaction_mode = (
            interaction_mode
            if interaction_mode in VALID_INTERACTION_MODES
            else "normal"
        )

        # Never resume transient activity from a saved snapshot.
        self.mode = "idle"
        self.is_listening = False
        self.is_speaking = False
