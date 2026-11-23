"""
NIRA Learning System (Phase 11)
Subsystems:
- web: Real-time search, verification, content extraction, and persistent knowledge base
- demonstration: Learning by demonstration, workflow extraction, and adaptive execution
- experience: Task reflection, failure pattern analysis, and tool reliability tracking
"""

from learning.demonstration.recorder import DemonstrationRecorder
from learning.demonstration.extractor import WorkflowExtractor
from learning.demonstration.storage import WorkflowStore
from learning.demonstration.runner import WorkflowRunner
from learning.experience.journal import ExperienceJournal
from learning.experience.reflector import ExperienceReflector

__all__ = [
    "DemonstrationRecorder",
    "WorkflowExtractor",
    "WorkflowStore",
    "WorkflowRunner",
    "ExperienceJournal",
    "ExperienceReflector",
]

