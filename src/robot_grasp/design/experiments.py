"""Lightweight filesystem-backed experiment registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict
import json


@dataclass
class ExperimentRegistry:
    """Registry that stores run metadata in a JSON index file."""

    root_dir: Path
    index_file: str = "registry.json"
    records: Dict[str, Dict[str, object]] = field(default_factory=dict)

    def load(self) -> None:
        """Load registry records from disk if the index file exists."""

        path = self.root_dir / self.index_file
        if not path.exists():
            self.records = {}
            return
        with open(path, "r") as handle:
            self.records = dict(json.load(handle) or {})

    def save(self) -> None:
        """Persist registry records to disk."""

        self.root_dir.mkdir(parents=True, exist_ok=True)
        path = self.root_dir / self.index_file
        with open(path, "w") as handle:
            json.dump(self.records, handle, indent=2)

    def upsert(self, run_id: str, payload: Dict[str, object]) -> None:
        """Insert or update a single run record by id."""

        self.records[str(run_id)] = dict(payload)
