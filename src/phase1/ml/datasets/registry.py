"""Dataset registry and manifest (M25.1 Plan B).

The registry keeps one entry per dataset version. The manifest records
the dataset content hash so a version can be verified later.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .models import Dataset


@dataclass
class RegistryEntry:
    """One dataset version in the registry."""

    dataset_id: str
    dataset_version: str
    source_type: str = ""
    license: str = "UNKNOWN"
    image_count: int = 0
    annotation_count: int = 0
    manifest_hash: str = ""
    registered_utc: str = ""
    path: str = ""

    def to_dict(self) -> dict:
        return {
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "source_type": self.source_type,
            "license": self.license,
            "image_count": self.image_count,
            "annotation_count": self.annotation_count,
            "manifest_hash": self.manifest_hash,
            "registered_utc": self.registered_utc,
            "path": self.path,
        }


def dataset_manifest_hash(dataset: Dataset) -> str:
    """Stable hash of the dataset content: ids, files and annotations."""
    digest = hashlib.sha256()
    digest.update(dataset.dataset_id.encode("utf-8"))
    digest.update(dataset.dataset_version.encode("utf-8"))
    for image in sorted(dataset.images, key=lambda i: i.image_id):
        digest.update(image.image_id.encode("utf-8"))
        digest.update(image.file.encode("utf-8"))
        digest.update(image.split.encode("utf-8"))
        for annotation in image.annotations:
            digest.update(annotation.class_name.encode("utf-8"))
            if annotation.bbox is not None:
                digest.update(
                    f"{annotation.bbox.x:.2f},{annotation.bbox.y:.2f},"
                    f"{annotation.bbox.width:.2f},"
                    f"{annotation.bbox.height:.2f}".encode("utf-8")
                )
    return digest.hexdigest()


class DatasetRegistry:
    """A JSON-backed registry of dataset versions."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._entries: list[RegistryEntry] = []
        self._load()

    def _load(self) -> None:
        if not self.path.is_file():
            return
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self._entries = [
            RegistryEntry(**entry) for entry in data.get("entries", [])
        ]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "entries": [e.to_dict() for e in self._entries],
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def register(self, dataset: Dataset, path: str = "") -> RegistryEntry:
        """Register a dataset version; a re-registration updates it."""
        entry = RegistryEntry(
            dataset_id=dataset.dataset_id,
            dataset_version=dataset.dataset_version,
            source_type=dataset.source_type,
            license=dataset.license,
            image_count=dataset.image_count,
            annotation_count=dataset.annotation_count,
            manifest_hash=dataset_manifest_hash(dataset),
            registered_utc=datetime.now(timezone.utc).isoformat(),
            path=path,
        )
        self._entries = [
            e for e in self._entries
            if not (
                e.dataset_id == entry.dataset_id
                and e.dataset_version == entry.dataset_version
            )
        ]
        self._entries.append(entry)
        self._save()
        return entry

    def list(self) -> list[RegistryEntry]:
        return list(self._entries)

    def get(self, dataset_id: str,
            dataset_version: str = "") -> RegistryEntry | None:
        for entry in self._entries:
            if entry.dataset_id != dataset_id:
                continue
            if dataset_version and entry.dataset_version != dataset_version:
                continue
            return entry
        return None
