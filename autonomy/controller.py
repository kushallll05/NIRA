from enum import Enum
from typing import Literal


class AutonomyLevel(str, Enum):
    """
    Autonomy levels defined in Section 6 & 7 of the NIRA Master Specification:

    - MANUAL: Explicit instructions only. Zero autonomous initiative.
    - ASSISTED: Suggest / prepare, but require confirmation before execution.
    - AUTONOMOUS: Execute permitted tasks and subgoals within bounded authority.
    - FULL_INITIATIVE: Proactively identify opportunities, schedule tasks, and execute.
    """

    MANUAL = "manual"
    ASSISTED = "assisted"
    AUTONOMOUS = "autonomous"
    FULL_INITIATIVE = "full_initiative"


class AutonomyController:
    """
    Controls Nira's active autonomy level and enforces initiative boundaries.

    Security Rule (Master Spec Section 6):
    Nira must not autonomously change authentication, permission enforcement,
    Secure Vault protections, Guardian authority, emergency shutdown,
    core security boundaries, or authority level.
    """

    def __init__(self, initial_level: AutonomyLevel | str = AutonomyLevel.AUTONOMOUS) -> None:
        self._level = self._normalize_level(initial_level)
        self._listeners: list = []

    @staticmethod
    def _normalize_level(level: AutonomyLevel | str) -> AutonomyLevel:
        if isinstance(level, AutonomyLevel):
            return level
        if isinstance(level, str):
            clean = level.strip().lower()
            for member in AutonomyLevel:
                if member.value == clean or member.name.lower() == clean:
                    return member
        raise ValueError(
            f"Invalid autonomy level: '{level}'. Valid levels: "
            f"{[m.value for m in AutonomyLevel]}"
        )

    @property
    def level(self) -> AutonomyLevel:
        """Current active autonomy level."""
        return self._level

    def set_level(
        self,
        new_level: AutonomyLevel | str,
        *,
        authenticated: bool = True,
    ) -> bool:
        """
        Change the autonomy level.
        Autonomous/unauthenticated tool actions cannot modify the authority level.
        """
        if not authenticated:
            return False

        normalized = self._normalize_level(new_level)
        if self._level != normalized:
            old = self._level
            self._level = normalized
            for listener in self._listeners:
                try:
                    listener(old, normalized)
                except Exception:
                    pass
        return True

    def add_listener(self, callback) -> None:
        """Register a callback for autonomy level change events."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def can_discover_opportunities(self) -> bool:
        """Whether background opportunity detection is active."""
        return self._level in (
            AutonomyLevel.ASSISTED,
            AutonomyLevel.AUTONOMOUS,
            AutonomyLevel.FULL_INITIATIVE,
        )

    def can_proactively_suggest(self) -> bool:
        """Whether Nira is permitted to generate proactive user suggestions."""
        return self._level in (
            AutonomyLevel.ASSISTED,
            AutonomyLevel.AUTONOMOUS,
            AutonomyLevel.FULL_INITIATIVE,
        )

    def can_autonomously_execute(self, risk_level: str = "safe") -> bool:
        """
        Whether Nira is permitted to execute a goal without prior prompt confirmation.

        - Manual: Never.
        - Assisted: Never (prepares suggestions only).
        - Autonomous: Permitted for 'safe' and 'controlled' actions.
        - Full Initiative: Permitted for 'safe' and 'controlled' actions.
        Sensitive or critical actions always defer to Guardian authorization rules.
        """
        clean_risk = risk_level.strip().lower()

        if self._level in (AutonomyLevel.MANUAL, AutonomyLevel.ASSISTED):
            return False

        if self._level == AutonomyLevel.AUTONOMOUS:
            return clean_risk in ("safe", "controlled")

        if self._level == AutonomyLevel.FULL_INITIATIVE:
            return clean_risk in ("safe", "controlled")

        return False

