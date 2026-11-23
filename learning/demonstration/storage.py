import json
from pathlib import Path

from learning.demonstration.models import Workflow


class WorkflowStore:
    """
    Persistent JSON storage for learned workflows in data/workflows.json.
    """

    def __init__(self, storage_path: Path | str = "data/workflows.json") -> None:
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, Workflow] = {}
        self._load()

    def _load(self) -> None:
        if not self.storage_path.is_file():
            self._cache = {}
            return

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                self._cache = {
                    item["workflow_id"]: Workflow.from_dict(item)
                    for item in data
                    if "workflow_id" in item
                }
        except Exception:
            self._cache = {}

    def _save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            data = [w.to_dict() for w in self._cache.values()]
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def save_workflow(self, workflow: Workflow) -> None:
        """Persist or update a workflow."""
        self._cache[workflow.workflow_id] = workflow
        self._save()

    def get_workflow(self, workflow_id: str) -> Workflow | None:
        return self._cache.get(workflow_id)

    def find_by_title(self, title: str) -> Workflow | None:
        clean = title.strip().lower()
        for wf in self._cache.values():
            if wf.title.lower() == clean:
                return wf
        return None

    def find_by_trigger(self, phrase: str) -> Workflow | None:
        clean = phrase.strip().lower()
        for wf in self._cache.values():
            if clean in [t.lower() for t in wf.trigger_phrases]:
                return wf
            if clean in wf.title.lower():
                return wf
        return None

    def list_workflows(self) -> list[Workflow]:
        return list(self._cache.values())

    def delete_workflow(self, workflow_id: str) -> bool:
        if workflow_id in self._cache:
            del self._cache[workflow_id]
            self._save()
            return True
        return False

