"""Dataset validation and quality checks (M25.1 Plan B).

Checks images and annotations and sorts the problems into quarantine
entries with an explanation. Nothing is deleted: a bad sample is moved to
the quarantine list and the caller decides what to do.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .models import Dataset, DatasetImage

# Supported image formats.
SUPPORTED_IMAGE_FORMATS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

# A bounding box smaller than this is degenerate.
MIN_BOX_PX = 1.0


@dataclass
class QuarantineEntry:
    """One sample that failed validation."""

    image_id: str
    file: str
    reason: str
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "image_id": self.image_id,
            "file": self.file,
            "reason": self.reason,
            "detail": self.detail,
        }


@dataclass
class ValidationReport:
    """Result of one dataset validation run."""

    checked: int = 0
    valid: int = 0
    quarantined: list[QuarantineEntry] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    status: str = "COMPLETED"

    @property
    def quarantine_count(self) -> int:
        return len(self.quarantined)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "checked": self.checked,
            "valid": self.valid,
            "quarantine_count": self.quarantine_count,
            "quarantined": [q.to_dict() for q in self.quarantined],
            "warnings": list(self.warnings),
        }


def image_sha256(path: Path) -> str:
    """SHA-256 of the file bytes."""
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def read_image_size(path: Path) -> tuple[int, int] | None:
    """Read the image size without decoding the pixels."""
    path = Path(path)
    if path.suffix.lower() not in SUPPORTED_IMAGE_FORMATS:
        return None
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    image = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
    if image is None:
        return None
    return (int(image.shape[1]), int(image.shape[0]))


def validate_image(
    image: DatasetImage,
    root: Path,
) -> QuarantineEntry | None:
    """Validate one image and its annotations.

    Returns a quarantine entry when the sample is unusable, None when it
    is valid.
    """
    path = Path(root) / image.file
    if not path.is_file():
        return QuarantineEntry(
            image_id=image.image_id, file=image.file,
            reason="MISSING_FILE",
        )
    if path.suffix.lower() not in SUPPORTED_IMAGE_FORMATS:
        return QuarantineEntry(
            image_id=image.image_id, file=image.file,
            reason="UNSUPPORTED_FORMAT",
            detail=path.suffix,
        )
    size = read_image_size(path)
    if size is None:
        return QuarantineEntry(
            image_id=image.image_id, file=image.file,
            reason="CORRUPT_IMAGE",
        )
    width, height = size
    if width <= 0 or height <= 0:
        return QuarantineEntry(
            image_id=image.image_id, file=image.file,
            reason="INVALID_DIMENSIONS",
            detail=f"{width}x{height}",
        )
    if image.width and image.height and (
        image.width != width or image.height != height
    ):
        return QuarantineEntry(
            image_id=image.image_id, file=image.file,
            reason="DIMENSION_MISMATCH",
            detail=(
                f"metadata {image.width}x{image.height}, "
                f"file {width}x{height}"
            ),
        )

    for annotation in image.annotations:
        if annotation.class_id < 0:
            return QuarantineEntry(
                image_id=image.image_id, file=image.file,
                reason="INVALID_CLASS_ID",
                detail=annotation.class_name,
            )
        box = annotation.bbox
        if box is None:
            continue
        if box.width < MIN_BOX_PX or box.height < MIN_BOX_PX:
            return QuarantineEntry(
                image_id=image.image_id, file=image.file,
                reason="DEGENERATE_BOX",
                detail=f"{box.width:.1f}x{box.height:.1f}",
            )
        if (
            box.x < 0 or box.y < 0
            or box.x + box.width > width
            or box.y + box.height > height
        ):
            return QuarantineEntry(
                image_id=image.image_id, file=image.file,
                reason="BOX_OUTSIDE_IMAGE",
                detail=annotation.class_name,
            )
    return None


def find_duplicates(
    images: list[DatasetImage],
    root: Path,
) -> dict[str, list[str]]:
    """Group images by SHA-256: exact duplicates share a hash."""
    by_hash: dict[str, list[str]] = {}
    for image in images:
        path = Path(root) / image.file
        if not path.is_file():
            continue
        digest = image_sha256(path)
        image.sha256 = digest
        by_hash.setdefault(digest, []).append(image.image_id)
    return {
        digest: ids for digest, ids in by_hash.items() if len(ids) > 1
    }


def validate_dataset(dataset: Dataset, root: Path) -> ValidationReport:
    """Validate every image in a dataset."""
    report = ValidationReport()
    for image in dataset.images:
        report.checked += 1
        entry = validate_image(image, root)
        if entry is None:
            report.valid += 1
        else:
            report.quarantined.append(entry)
    duplicates = find_duplicates(dataset.images, root)
    for digest, ids in duplicates.items():
        report.warnings.append(
            f"Duplicate images share hash {digest[:12]}: {', '.join(ids)}"
        )
    if not dataset.images:
        report.status = "NOT_VERIFIED"
    return report
