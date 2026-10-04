from dataclasses import dataclass


@dataclass
class NiraIdentity:
    name: str = "Nira"
    version: str = "0.1.0"
    role: str = "Autonomous Desktop AI Agent"

    def describe(self) -> str:
        return f"{self.name} v{self.version} - {self.role}"