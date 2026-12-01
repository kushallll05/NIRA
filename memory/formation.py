
from dataclasses import dataclass
import re

from memory.manager import MemoryManager
from memory.models import Memory


@dataclass
class MemoryDecision:
    """Describes whether information should be remembered."""

    should_remember: bool
    memory_type: str = "general"
    importance: float = 0.5
    reason: str = ""


class MemoryFormation:
    """Deterministic selection of useful, lasting information."""

    PREFERENCE_MARKERS = (
        "i prefer ",
        "i like ",
        "i love ",
        "i hate ",
        "my favorite ",
        "my favourite ",
        "i usually ",
        "i always ",
        "i don't like ",
        "i dont like ",
        "i dislike ",
    )

    IDENTITY_MARKERS = (
        "my name is ",
        "call me ",
        "i am studying ",
        "i'm studying ",
        "i study ",
        "i work as ",
        "i'm a ",
        "i am a ",
    )

    PROJECT_MARKERS = (
        "i'm working on ",
        "i am working on ",
        "my project is ",
        "i'm building ",
        "i am building ",
        "i started building ",
        "i started working on ",
        "i'm developing ",
        "i am developing ",
    )

    EXPLICIT_MEMORY_MARKERS = (
        "remember that ",
        "remember this: ",
        "remember this ",
        "remember to ",
        "remember ",
        "save that ",
        "save this: ",
        "save this ",
        "save ",
        "don't forget that ",
        "dont forget that ",
        "don't forget ",
        "dont forget ",
        "keep in mind that ",
        "keep in mind ",
        "note down that ",
        "note that ",
        "note down ",
        "store that ",
        "store this: ",
        "store ",
    )

    PASSWORD_TOKEN_PAT = r"(?:passwords?|passords?|paswords?|passwrods?|passwards?|psswords?|passowrds?|pwds?)"

    CORRECTION_MARKERS = (
        "actually, ",
        "actually ",
        "correction: ",
        "correction ",
        "to correct that, ",
        "that's changed: ",
        "that has changed: ",
        "update: ",
        "update ",
        "instead, ",
        "instead ",
        "but i said ",
        "i said ",
        "like i said ",
        "i told you ",
    )

    def __init__(self, memory: MemoryManager) -> None:
        self.memory = memory
        self.enabled: bool = True

    def evaluate(self, user_input: str) -> MemoryDecision:
        """Determine whether a message contains lasting information."""

        text = user_input.strip()
        if not text:
            return MemoryDecision(False, reason="Empty input.")

        lowered = text.casefold()

        for marker in self.EXPLICIT_MEMORY_MARKERS:
            if lowered.startswith(marker):
                remainder = text[len(marker):].strip()
                if remainder:
                    classified = self._classify(remainder.casefold())
                    if classified:
                        return MemoryDecision(
                            True,
                            memory_type=classified[0],
                            importance=classified[1],
                            reason=f"User explicitly requested memory: {classified[2]}",
                        )
                    return MemoryDecision(
                        True,
                        memory_type="general",
                        importance=0.9,
                        reason="User explicitly requested memory.",
                    )
                return MemoryDecision(
                    False,
                    reason="Explicit memory request contained no information.",
                )

        # A correction is worth remembering only when it contains
        # a recognizable lasting fact.
        corrected_text = self._remove_correction_prefix(text)
        corrected_lower = corrected_text.casefold()

        if corrected_text != text:
            category = self._classify(corrected_lower)
            if category:
                memory_type, importance, reason = category
                return MemoryDecision(
                    True,
                    memory_type=memory_type,
                    importance=importance,
                    reason=f"Updated information: {reason}",
                )

        if text.endswith("?") or len(text.split()) < 3:
            return MemoryDecision(
                False,
                reason="Question or short conversational fragment.",
            )

        category = self._classify(lowered)
        if category:
            memory_type, importance, reason = category
            return MemoryDecision(
                True,
                memory_type=memory_type,
                importance=importance,
                reason=reason,
            )

        return MemoryDecision(
            False,
            reason="No memory-worthy pattern detected.",
        )

    @classmethod
    def _classify(
        cls,
        lowered: str,
    ) -> tuple[str, float, str] | None:
        if any(re.search(pat, lowered) for pat in (
            rf"(?:my\s+)?(?:\w+\s+)?{cls.PASSWORD_TOKEN_PAT}\s+(?:is|as|to|=|:)\s*.+",
            rf"{cls.PASSWORD_TOKEN_PAT}\s+(?:for\s+)?\w+\s+(?:is|as|to|=|:)\s*.+",
            r"(?:api[_\-\s]?key|secret|token)\s+(?:is|as|to|=|:)\s*.+",
        )):
            return "credential", 1.0, "Detected user credential or password."

        if lowered.startswith(cls.PREFERENCE_MARKERS):
            return "preference", 0.8, "Detected a user preference."

        if lowered.startswith(cls.IDENTITY_MARKERS):
            return (
                "identity",
                0.9,
                "Detected user identity or background information.",
            )

        if lowered.startswith(cls.PROJECT_MARKERS):
            return "project", 0.8, "Detected ongoing project information."

        return None

    @classmethod
    def _remove_correction_prefix(cls, text: str) -> str:
        lowered = text.casefold()

        for marker in cls.CORRECTION_MARKERS:
            if lowered.startswith(marker):
                return text[len(marker):].strip()

        return text

    def process(self, user_input: str) -> Memory | None:
        """Store useful information without guessing what to overwrite."""
        if not self.enabled:
            return None

        decision = self.evaluate(user_input)
        if not decision.should_remember:
            return None

        content = user_input.strip()
        lowered = content.casefold()

        for marker in self.EXPLICIT_MEMORY_MARKERS:
            if lowered.startswith(marker):
                content = content[len(marker):].strip()
                break

        content = self._remove_correction_prefix(content)

        if not content:
            return None

        return self.memory.remember(
            content=content,
            memory_type=decision.memory_type,
            importance=decision.importance,
            metadata={
                "formation_reason": decision.reason,
                "formation_method": "rule_based",
            },
        )
