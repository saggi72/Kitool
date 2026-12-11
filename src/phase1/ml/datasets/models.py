"""Canonical PCB dataset schema (M25.1 Plan B).

One dataset is a set of images with annotations. The schema keeps the
image annotations independent of the KiCad component identity: the link
to a KiCad reference is an explicit mapping, never an assumption.

Every model serializes to a plain dict so the dataset can be stored as
JSON without a custom encoder.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Source types.
SOURCE_REAL_PHOTO = "real_photo"
SOURCE_SYNTHETIC_KICAD = "synthetic_kicad"
SOURCE_MICROSCOPE = "microscope"
SOURCE_CAD_RENDER = "cad_render"
SOURCE_UNKNOWN = "unknown"

SOURCE_TYPES = {
    SOURCE_REAL_PHOTO, SOURCE_SYNTHETIC_KICAD, SOURCE_MICROSCOPE,
    SOURCE_CAD_RENDER, SOURCE_UNKNOWN,
}

# Annotation sources.
ANN_MANUAL = "manual"
ANN_MODEL = "model"
ANN_KICAD = "kicad"
ANN_IMPORTED = "imported"

# Verification statuses.
VERIFIED = "VERIFIED"
UNVERIFIED = "UNVERIFIED"
REJECTED = "REJECTED"

# Split names.
SPLIT_TRAIN = "train"
SPLIT_VAL = "val"
SPLIT_TEST = "test"

SPLITS = {SPLIT_TRAIN, SPLIT_VAL, SPLIT_TEST}


@dataclass
class BoundingBox:
    """One axis-aligned bounding box in image pixels."""

    x: float
    y: float
    width: float
    height: float

    @property
    def area(self) -> float:
        return self.width * self.height

    def to_dict(self) -> dict:
        return {
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "width": round(self.width, 2),
            "height": round(self.height, 2),
        }


@dataclass
class Annotation:
    """One annotation on one image.

    The class is a dataset class, not a KiCad reference. The optional
    ``kicad_reference`` links the annotation to a footprint when the
    mapping is known.
    """

    class_id: int
    class_name: str
    bbox: BoundingBox | None = None
    polygon: list[tuple[float, float]] = field(default_factory=list)
    confidence: float = 1.0
    kicad_reference: str = ""
    footprint_id: str = ""
    source: str = ANN_IMPORTED
    verification: str = UNVERIFIED

    def to_dict(self) -> dict:
        return {
            "class_id": self.class_id,
            "class_name": self.class_name,
            "bbox": self.bbox.to_dict() if self.bbox else None,
            "polygon": [[round(x, 2), round(y, 2)] for x, y in self.polygon],
            "confidence": round(self.confidence, 3),
            "kicad_reference": self.kicad_reference,
            "footprint_id": self.footprint_id,
            "source": self.source,
            "verification": self.verification,
        }


@dataclass
class DatasetImage:
    """One image with its annotations."""

    image_id: str
    file: str
    width: int = 0
    height: int = 0
    board_id: str = ""
    split: str = ""
    annotations: list[Annotation] = field(default_factory=list)
    sha256: str = ""

    def to_dict(self) -> dict:
        return {
            "image_id": self.image_id,
            "file": self.file,
            "width": self.width,
            "height": self.height,
            "board_id": self.board_id,
            "split": self.split,
            "sha256": self.sha256,
            "annotation_count": len(self.annotations),
            "annotations": [a.to_dict() for a in self.annotations],
        }


@dataclass
class Dataset:
    """One dataset version."""

    dataset_id: str
    dataset_version: str = "1.0.0"
    source_type: str = SOURCE_UNKNOWN
    source_url: str = ""
    license: str = "UNKNOWN"
    classes: list[str] = field(default_factory=list)
    images: list[DatasetImage] = field(default_factory=list)
    created_utc: str = ""
    provenance: str = ""

    def __post_init__(self) -> None:
        if self.source_type not in SOURCE_TYPES:
            raise ValueError(f"Unknown source type: {self.source_type}")

    @property
    def image_count(self) -> int:
        return len(self.images)

    @property
    def annotation_count(self) -> int:
        return sum(len(image.annotations) for image in self.images)

    def split_counts(self) -> dict[str, int]:
        counts = {SPLIT_TRAIN: 0, SPLIT_VAL: 0, SPLIT_TEST: 0, "": 0}
        for image in self.images:
            counts[image.split] = counts.get(image.split, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "source_type": self.source_type,
            "source_url": self.source_url,
            "license": self.license,
            "classes": list(self.classes),
            "image_count": self.image_count,
            "annotation_count": self.annotation_count,
            "split_counts": self.split_counts(),
            "created_utc": self.created_utc,
            "provenance": self.provenance,
            "images": [image.to_dict() for image in self.images],
        }
