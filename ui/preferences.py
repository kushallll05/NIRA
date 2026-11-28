"""Persistent UI & Floating Orb layout preferences store."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any


DEFAULT_PREFERENCES_PATH = Path("data") / "ui_preferences.json"

MIN_ORB_SIZE = 56
MAX_ORB_SIZE = 140
DEFAULT_ORB_SIZE = 80

MIN_ORB_OPACITY = 0.2
MAX_ORB_OPACITY = 1.0
DEFAULT_ORB_OPACITY = 1.0


def clamp_orb_size(size: Any) -> int:
    try:
        val = int(round(float(size)))
    except (TypeError, ValueError):
        return DEFAULT_ORB_SIZE
    return max(MIN_ORB_SIZE, min(MAX_ORB_SIZE, val))


def clamp_orb_opacity(opacity: Any) -> float:
    try:
        val = float(opacity)
    except (TypeError, ValueError):
        return DEFAULT_ORB_OPACITY
    return round(max(MIN_ORB_OPACITY, min(MAX_ORB_OPACITY, val)), 2)


@dataclass
class OrbPreferences:
    """Visual and position preferences for the NIRA Floating Orb."""

    x: int | None = None
    y: int | None = None
    size: int = DEFAULT_ORB_SIZE
    opacity: float = DEFAULT_ORB_OPACITY

    def __post_init__(self) -> None:
        self.x = int(self.x) if self.x is not None else None
        self.y = int(self.y) if self.y is not None else None
        self.size = clamp_orb_size(self.size)
        self.opacity = clamp_orb_opacity(self.opacity)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OrbPreferences":
        if not isinstance(data, dict):
            return cls()
        raw_x = data.get("x")
        raw_y = data.get("y")
        try:
            x = int(raw_x) if raw_x is not None else None
        except (TypeError, ValueError):
            x = None
        try:
            y = int(raw_y) if raw_y is not None else None
        except (TypeError, ValueError):
            y = None
        return cls(
            x=x,
            y=y,
            size=data.get("size", DEFAULT_ORB_SIZE),
            opacity=data.get("opacity", DEFAULT_ORB_OPACITY),
        )


class UIPreferencesStore:
    """Atomic JSON store for NIRA desktop UI layout and appearance preferences."""

    def __init__(self, storage_path: str | Path | None = None) -> None:
        self.storage_path = Path(storage_path) if storage_path else DEFAULT_PREFERENCES_PATH

    def load(self) -> OrbPreferences:
        """Load saved preferences from disk or return defaults if missing/corrupt."""
        if not self.storage_path.is_file():
            return OrbPreferences()
        try:
            raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                orb_data = raw.get("orb", raw)
                if isinstance(orb_data, dict):
                    return OrbPreferences.from_dict(orb_data)
        except Exception:
            pass
        return OrbPreferences()

    def save(self, prefs: OrbPreferences) -> OrbPreferences:
        """Persist validated orb preferences atomically to disk."""
        clean = OrbPreferences(
            x=prefs.x,
            y=prefs.y,
            size=prefs.size,
            opacity=prefs.opacity,
        )
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.storage_path.with_suffix(".tmp")
        payload = {"orb": clean.to_dict()}
        temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp_path.replace(self.storage_path)
        return clean

    def reset(self) -> OrbPreferences:
        """Reset stored UI preferences back to defaults."""
        return self.save(OrbPreferences())

