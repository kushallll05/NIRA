from dataclasses import dataclass, field


@dataclass
class Intent:
    """
    Represents what Nira believes the user is trying to accomplish.

    Attributes
    ----------
    name:
        A short identifier for the intent type.
        Common values: ``"conversation"``, ``"action_request"``.
    confidence:
        How certain the engine is about this classification (0.0–1.0).
    requires_action:
        True when Nira should create an autonomous Goal and execute
        real-world tools (browser, filesystem, desktop, etc.).
    action_type:
        Broad category of the requested action.
        Common values: ``"browse"``, ``"search"``, ``"system"``, ``"chat"``.
        Empty string when ``requires_action`` is False.
    goal_title:
        A clean, human-readable title ready to pass to ``GoalManager``.
        Only meaningful when ``requires_action`` is True.
    extracted_target:
        The specific subject or URL mentioned in the request
        (e.g. ``"Python docs"`` or ``"https://example.com"``).
    """

    name: str
    confidence: float = 0.0
    requires_action: bool = False
    action_type: str = ""
    goal_title: str = ""
    extracted_target: str = ""