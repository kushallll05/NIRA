from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class NiraEvent:
    name: str
    data: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )