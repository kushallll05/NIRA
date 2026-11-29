from dataclasses import dataclass, field
from pathlib import Path


def read_app_version(default: str = "0.1.0") -> str:
    """Read the authoritative application version from the repository VERSION file."""
    version_file = Path(__file__).resolve().parent.parent.parent / "VERSION"
    if version_file.is_file():
        try:
            raw = version_file.read_text(encoding="utf-8").strip()
            if raw:
                return raw
        except OSError:
            pass
    return default


@dataclass
class NiraIdentity:
    name: str = "Nira"
    version: str = field(default_factory=read_app_version)
    role: str = "Autonomous Desktop AI Agent"

    def describe(self) -> str:
        return f"{self.name} v{self.version} - {self.role}"
