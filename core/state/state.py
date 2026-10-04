from dataclasses import dataclass
from datetime import datetime


@dataclass
class NiraState:
    current_task: str | None = None
    current_focus: str | None = None
    mode: str = "idle"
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