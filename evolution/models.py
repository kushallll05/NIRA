"""Data models for Phase 14 Evolution Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class CapabilitySpec:
    """Definition of a missing or requested capability to develop."""

    capability_id: str
    name: str
    description: str
    reason: str
    target_files: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class EvolutionPlan:
    """Proposed file changes and sandbox tests for a capability."""

    spec: CapabilitySpec
    changes: dict[str, str]
    test_files: dict[str, str] = field(default_factory=dict)


@dataclass
class EvolutionResult:
    """Outcome of running an evolution experiment through sandbox, review, and deploy."""

    experiment_id: str
    version: str
    status: str  # "deployed", "rolled_back", "rejected", "failed_tests", "blocked"
    sandbox_dir: str = ""
    tests_passed: bool = False
    test_output: str = ""
    security_approved: bool = False
    security_reason: str = ""
    rolled_back: bool = False
    error: str = ""
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

