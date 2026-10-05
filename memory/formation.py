from dataclasses import dataclass

from memory.manager import MemoryManager
from memory.models import Memory


@dataclass
class MemoryDecision:
    """
    Describes whether a piece of information should be remembered.
    """

    should_remember: bool
    memory_type: str = "general"
    importance: float = 0.5
    reason: str = ""


class MemoryFormation:
    """
    Decides whether user information is worth storing.

    The initial implementation uses deterministic rules so that
    memory formation is predictable and easy to test.
    """

    def __init__(
        self,
        memory: MemoryManager,
    ) -> None:
        self.memory = memory

    def evaluate(
        self,
        user_input: str,
    ) -> MemoryDecision:
        """
        Evaluate user input and decide whether it contains
        information worth remembering.
        """

        text = user_input.strip()

        if not text:
            return MemoryDecision(
                should_remember=False,
                reason="Empty input.",
            )

        lowered = text.lower()

        preference_markers = (
            "i prefer ",
            "i like ",
            "i love ",
            "i hate ",
            "my favorite ",
            "i usually ",
            "i always ",
        )

        identity_markers = (
    "my name is ",
)

        project_markers = (
            "i'm working on ",
            "i am working on ",
            "my project is ",
            "i'm building ",
            "i am building ",
        )

        if lowered.startswith(preference_markers):
            return MemoryDecision(
                should_remember=True,
                memory_type="preference",
                importance=0.8,
                reason="Detected a user preference.",
            )

        if lowered.startswith(identity_markers):
            return MemoryDecision(
                should_remember=True,
                memory_type="identity",
                importance=0.9,
                reason="Detected user identity information.",
            )

        if lowered.startswith(project_markers):
            return MemoryDecision(
                should_remember=True,
                memory_type="project",
                importance=0.8,
                reason="Detected project information.",
            )

        return MemoryDecision(
            should_remember=False,
            reason="No memory-worthy pattern detected.",
        )

    def process(
        self,
        user_input: str,
    ) -> Memory | None:
        """
        Evaluate user input and store it when appropriate.
        """

        decision = self.evaluate(user_input)

        if not decision.should_remember:
            return None

        return self.memory.remember(
            content=user_input.strip(),
            memory_type=decision.memory_type,
            importance=decision.importance,
            metadata={
                "formation_reason": decision.reason,
                "formation_method": "rule_based",
            },
        )