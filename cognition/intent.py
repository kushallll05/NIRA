from dataclasses import dataclass


@dataclass
class Intent:
    """
    Represents what Nira believes the user is trying to accomplish.
    """

    name: str
    confidence: float = 0.0
    requires_action: bool = False