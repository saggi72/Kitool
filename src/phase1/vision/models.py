"""Vision data models (M24).

Every model carries its source, confidence and status. The image is never
authoritative for electrical or geometric facts: KiCad data stays the
source of truth, and the vision models record what the image shows.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Image kinds. The assumptions differ per kind, so they are never mixed.
KIND_RENDER = "RENDER"              # KiCad-generated render, orthographic
KIND_PHOTOGRAPH = "PHOTOGRAPH"      # real board photograph, perspective
KIND_SCREENSHOT = "SCREENSHOT"      # PCB editor screenshot
KIND_ASSEMBLY = "ASSEMBLY"          # assembly inspection image
KIND_UNKNOWN = "UNKNOWN"

IMAGE_KINDS = {
    KIND_RENDER, KIND_PHOTOGRAPH, KIND_SCREENSHOT, KIND_ASSEMBLY, KIND_UNKNOWN,
}

# Detection statuses.
MATCHED = "MATCHED"
PARTIALLY_MATCHED = "PARTIALLY_MATCHED"
AMBIGUOUS = "AMBIGUOUS"
UNMATCHED = "UNMATCHED"
NOT_VERIFIED = "NOT_VERIFIED"

MATCH_STATUSES = {
    MATCHED, PARTIALLY_MATCHED, AMBIGUOUS, UNMATCHED, NOT_VERIFIED,
}

# Feature kinds.
FEATURE_BOARD = "BOARD_BOUNDARY"
FEATURE_COMPONENT = "COMPONENT_REGION"
FEATURE_PAD = "PAD"
FEATURE_CONNECTOR = "CONNECTOR_REGION"
FEATURE_COPPER = "COPPER_REGION"
FEATURE_SILKSCREEN = "SILKSCREEN"
FEATURE_EMPTY = "EMPTY_REGION"

FEATURE_KINDS = {
    FEATURE_BOARD, FEATURE_COMPONENT, FEATURE_PAD, FEATURE_CONNECTOR,
    FEATURE_COPPER, FEATURE_SILKSCREEN, FEATURE_EMPTY,
}

# Inspection statuses, matching the Kitool finding contract.
PASS = "PASS"
FAIL = "FAIL"
WARNING = "WARNING"
INFO = "INFO"
NEEDS_REVIEW = "NEEDS_REVIEW"
NOT_APPLICABLE = "NOT_APPLICABLE"
WAIVED = "WAIVED"

INSPECTION_STATUSES = {
    PASS, FAIL, WARNING, INFO, NEEDS_REVIEW, NOT_APPLICABLE, WAIVED,
}


@dataclass
class ImageMetadata:
    """What is known about one input image."""

    path: str = ""
    image_kind: str = KIND_UNKNOWN
    format: str = ""
    width: int = 0
    height: int = 0
    channels: int = 0
    color_space: str = ""
    sha256: str = ""
    preprocessing: list[str] = field(default_factory=list)
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "image_kind": self.image_kind,
            "format": self.format,
            "width": self.width,
            "height": self.height,
            "channels": self.channels,
            "color_space": self.color_space,
            "sha256": self.sha256,
            "preprocessing": list(self.preprocessing),
            "status": self.status,
        }


@dataclass
class PCBFeature:
    """One detected feature in the image."""

    feature_id: str
    kind: str
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0
    rotation_deg: float = 0.0
    confidence: float = 0.0
    method: str = ""
    image_region: dict = field(default_factory=dict)
    kicad_reference: str = ""
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "feature_id": self.feature_id,
            "kind": self.kind,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "rotation_deg": round(self.rotation_deg, 2),
            "confidence": round(self.confidence, 3),
            "method": self.method,
            "image_region": dict(self.image_region),
            "kicad_reference": self.kicad_reference,
            "status": self.status,
        }


@dataclass
class BoardBoundary:
    """The board outline found in the image."""

    points: list[tuple[float, float]] = field(default_factory=list)
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0
    rotation_deg: float = 0.0
    confidence: float = 0.0
    method: str = ""
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "points": [[round(x, 4), round(y, 4)] for x, y in self.points],
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "rotation_deg": round(self.rotation_deg, 2),
            "confidence": round(self.confidence, 3),
            "method": self.method,
            "status": self.status,
        }


@dataclass
class CoordinateTransform:
    """Image-to-PCB coordinate transform.

    The transform is affine: PCB = scale * image + offset, with an optional
    rotation. The rotation is stored in degrees, counter-clockwise.
    """

    scale_x: float = 1.0
    scale_y: float = 1.0
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0
    rotation_deg: float = 0.0
    method: str = ""
    status: str = NOT_VERIFIED

    def image_to_pcb(self, x_px: float, y_px: float) -> tuple[float, float]:
        """Map an image pixel to PCB millimetres."""
        import math

        radians = math.radians(self.rotation_deg)
        cos_a = math.cos(radians)
        sin_a = math.sin(radians)
        sx = x_px * self.scale_x
        sy = y_px * self.scale_y
        x_mm = sx * cos_a - sy * sin_a + self.offset_x_mm
        y_mm = sx * sin_a + sy * cos_a + self.offset_y_mm
        return (x_mm, y_mm)

    def to_dict(self) -> dict:
        return {
            "scale_x": round(self.scale_x, 6),
            "scale_y": round(self.scale_y, 6),
            "offset_x_mm": round(self.offset_x_mm, 4),
            "offset_y_mm": round(self.offset_y_mm, 4),
            "rotation_deg": round(self.rotation_deg, 3),
            "method": self.method,
            "status": self.status,
        }


@dataclass
class RegistrationResult:
    """Result of registering an image to the PCB coordinate system."""

    transform: CoordinateTransform | None = None
    anchor_count: int = 0
    position_error_mm: float = 0.0
    rotation_error_deg: float = 0.0
    scale_error: float = 0.0
    confidence: float = 0.0
    status: str = NOT_VERIFIED
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "transform": self.transform.to_dict() if self.transform else None,
            "anchor_count": self.anchor_count,
            "position_error_mm": round(self.position_error_mm, 4),
            "rotation_error_deg": round(self.rotation_error_deg, 3),
            "scale_error": round(self.scale_error, 6),
            "confidence": round(self.confidence, 3),
            "status": self.status,
            "reason": self.reason,
        }


@dataclass
class ComponentDetection:
    """One component body found in the image."""

    detection_id: str
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0
    rotation_deg: float = 0.0
    confidence: float = 0.0
    method: str = ""
    image_region: dict = field(default_factory=dict)
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "detection_id": self.detection_id,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "rotation_deg": round(self.rotation_deg, 2),
            "confidence": round(self.confidence, 3),
            "method": self.method,
            "image_region": dict(self.image_region),
            "status": self.status,
        }


@dataclass
class ComponentMatch:
    """A detection matched to a KiCad footprint."""

    detection_id: str
    reference: str = ""
    footprint: str = ""
    position_error_mm: float = 0.0
    size_error_mm: float = 0.0
    rotation_error_deg: float = 0.0
    confidence: float = 0.0
    status: str = NOT_VERIFIED
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "detection_id": self.detection_id,
            "reference": self.reference,
            "footprint": self.footprint,
            "position_error_mm": round(self.position_error_mm, 4),
            "size_error_mm": round(self.size_error_mm, 4),
            "rotation_error_deg": round(self.rotation_error_deg, 2),
            "confidence": round(self.confidence, 3),
            "status": self.status,
            "evidence": list(self.evidence),
        }


@dataclass
class FunctionalRegion:
    """A functional region on the board."""

    region_id: str
    block_id: str = ""
    components: list[str] = field(default_factory=list)
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0
    compactness: float = 0.0
    fragmentation: float = 0.0
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "region_id": self.region_id,
            "block_id": self.block_id,
            "components": list(self.components),
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "compactness": round(self.compactness, 3),
            "fragmentation": round(self.fragmentation, 3),
            "status": self.status,
        }


@dataclass
class VisualInspectionFinding:
    """One visual inspection result."""

    rule_id: str
    category: str
    severity: str
    status: str
    description: str
    subject: str = ""
    components: list[str] = field(default_factory=list)
    coordinates: dict = field(default_factory=dict)
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    suggested_action: str = ""

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "status": self.status,
            "description": self.description,
            "subject": self.subject,
            "components": list(self.components),
            "coordinates": dict(self.coordinates),
            "evidence": list(self.evidence),
            "confidence": round(self.confidence, 3),
            "suggested_action": self.suggested_action,
        }


@dataclass
class ReferenceLayout:
    """A reference layout: the expected component placement.

    The reference comes from a known-good board or a KiCad board file.
    It stores the component centres in millimetres; the comparison never
    needs pixel similarity, only the placement geometry.
    """

    name: str = ""
    source: str = ""
    components: dict = field(default_factory=dict)  # ref -> {x_mm, y_mm}
    board_width_mm: float = 0.0
    board_height_mm: float = 0.0
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "source": self.source,
            "components": {
                ref: {
                    "x_mm": round(float(pos.get("x_mm", 0.0)), 4),
                    "y_mm": round(float(pos.get("y_mm", 0.0)), 4),
                }
                for ref, pos in self.components.items()
            },
            "board_width_mm": round(self.board_width_mm, 4),
            "board_height_mm": round(self.board_height_mm, 4),
            "status": self.status,
        }


@dataclass
class LayoutDeviation:
    """One component whose position differs from the reference."""

    reference: str
    x_mm: float = 0.0
    y_mm: float = 0.0
    reference_x_mm: float = 0.0
    reference_y_mm: float = 0.0
    distance_mm: float = 0.0
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "reference_x_mm": round(self.reference_x_mm, 4),
            "reference_y_mm": round(self.reference_y_mm, 4),
            "distance_mm": round(self.distance_mm, 4),
            "status": self.status,
        }


@dataclass
class LayoutComparisonResult:
    """Result of comparing the current layout to a reference."""

    reference_name: str = ""
    deviations: list[LayoutDeviation] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    matched_count: int = 0
    max_deviation_mm: float = 0.0
    mean_deviation_mm: float = 0.0
    status: str = NOT_VERIFIED

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "reference_name": self.reference_name,
            "status": self.status,
            "matched_count": self.matched_count,
            "missing": list(self.missing),
            "extra": list(self.extra),
            "max_deviation_mm": round(self.max_deviation_mm, 4),
            "mean_deviation_mm": round(self.mean_deviation_mm, 4),
            "deviations": [d.to_dict() for d in self.deviations],
        }
