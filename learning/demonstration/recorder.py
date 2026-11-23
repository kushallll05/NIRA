from datetime import datetime, timezone
from typing import Any

from learning.demonstration.models import ActionRecord


class DemonstrationRecorder:
    """
    Records permitted user interactions and tool sequences during a demonstration session.
    """

    def __init__(self) -> None:
        self._is_recording: bool = False
        self._current_session_name: str = ""
        self._recorded_actions: list[ActionRecord] = []
        self._started_at: datetime | None = None

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    @property
    def current_session_name(self) -> str:
        return self._current_session_name

    def start_recording(self, session_name: str = "Demonstration Session") -> bool:
        """Begin a new demonstration recording session."""
        if self._is_recording:
            return False

        self._is_recording = True
        self._current_session_name = session_name
        self._recorded_actions = []
        self._started_at = datetime.now(timezone.utc)
        return True

    def record_action(
        self,
        action_type: str,
        target: str = "",
        value: Any = None,
        **metadata: Any,
    ) -> ActionRecord | None:
        """Log an observed action in the active recording session."""
        if not self._is_recording:
            return None

        record = ActionRecord(
            action_type=action_type.strip().lower(),
            target=str(target).strip(),
            value=value,
            metadata=dict(metadata),
        )

        self._recorded_actions.append(record)
        return record

    def stop_recording(self) -> list[ActionRecord]:
        """Finalize and return the list of recorded demonstration actions."""
        if not self._is_recording:
            return []

        self._is_recording = False
        captured = list(self._recorded_actions)
        self._recorded_actions = []
        self._started_at = None
        self._current_session_name = ""
        return captured

