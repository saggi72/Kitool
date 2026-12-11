"""Model registry (M25.1 Plan C).

Every trained model is registered with its dataset version, config,
metrics and file hash. A model cannot be marked VALIDATED without passing
the evaluation criteria.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# Model statuses.
EXPERIMENTAL = "EXPERIMENTAL"
TRAINED = "TRAINED"
VALIDATED = "VALIDATED"
REJECTED = "REJECTED"
PRODUCTION_CANDIDATE = "PRODUCTION_CANDIDATE"

STATUSES = {
    EXPERIMENTAL, TRAINED, VALIDATED, REJECTED, PRODUCTION_CANDIDATE,
}

# A model needs this F1 on the test split to be VALIDATED.
MIN_VALIDATED_F1 = 0.5


@dataclass
class ModelEntry:
    """One model version in the registry."""

    model_id: str
    model_version: str = "1.0.0"
    architecture: str = ""
    backend: str = ""
    dataset_id: str = ""
    dataset_version: str = ""
    training_config: dict = field(default_factory=dict)
    source_checkpoint: str = ""
    training_timestamp: str = ""
    metrics: dict = field(default_factory=dict)
    test_board_ids: list[str] = field(default_factory=list)
    license: str = "UNKNOWN"
    model_file_hash: str = ""
    model_path: str = ""
    status: str = EXPERIMENTAL

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"Unknown model status: {self.status}")

    def to_dict(self) -> dict:
        return {
            "model_id": self.model_id,
            "model_version": self.model_version,
            "architecture": self.architecture,
            "backend": self.backend,
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "training_config": dict(self.training_config),
            "source_checkpoint": self.source_checkpoint,
            "training_timestamp": self.training_timestamp,
            "metrics": dict(self.metrics),
            "test_board_ids": list(self.test_board_ids),
            "license": self.license,
            "model_file_hash": self.model_file_hash,
            "model_path": self.model_path,
            "status": self.status,
        }


def file_sha256(path: Path) -> str:
    """SHA-256 of a model file."""
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def validation_decision(metrics: dict) -> tuple[str, str]:
    """Decide the status from the test metrics.

    Returns (status, reason). A model is VALIDATED only when the test F1
    reaches the threshold; otherwise it stays TRAINED.
    """
    f1 = float(metrics.get("f1", 0.0))
    if metrics.get("status") == "NOT_VERIFIED":
        return TRAINED, "The test split produced no metric."
    if f1 >= MIN_VALIDATED_F1:
        return VALIDATED, f"Test F1 {f1:.3f} reaches the threshold."
    return TRAINED, f"Test F1 {f1:.3f} is below the threshold."


class ModelRegistry:
    """A JSON-backed registry of model versions."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._entries: list[ModelEntry] = []
        self._load()

    def _load(self) -> None:
        if not self.path.is_file():
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self._entries = [
            ModelEntry(**entry) for entry in data.get("models", [])
        ]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps({
                "schema_version": 1,
                "models": [e.to_dict() for e in self._entries],
            }, indent=2),
            encoding="utf-8",
        )

    def register(self, entry: ModelEntry) -> ModelEntry:
        """Register a model; a re-registration updates it."""
        if not entry.training_timestamp:
            entry.training_timestamp = datetime.now(timezone.utc).isoformat()
        self._entries = [
            e for e in self._entries
            if not (
                e.model_id == entry.model_id
                and e.model_version == entry.model_version
            )
        ]
        self._entries.append(entry)
        self._save()
        return entry

    def list(self) -> list[ModelEntry]:
        return list(self._entries)

    def get(self, model_id: str,
            model_version: str = "") -> ModelEntry | None:
        for entry in self._entries:
            if entry.model_id != model_id:
                continue
            if model_version and entry.model_version != model_version:
                continue
            return entry
        return None

    def set_status(self, model_id: str, status: str,
                   model_version: str = "") -> ModelEntry | None:
        """Change the status of a registered model."""
        if status not in STATUSES:
            raise ValueError(f"Unknown model status: {status}")
        entry = self.get(model_id, model_version)
        if entry is None:
            return None
        entry.status = status
        self._save()
        return entry
