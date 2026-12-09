"""Component recognition and KiCad correlation (M24.4).

Matches image detections to KiCad footprints. The KiCad PCB data is the
authoritative source for component identity and coordinates; the image
detection only confirms or questions it.

The matching uses position, size and rotation. A detection that matches
one footprint clearly is MATCHED; a detection that fits several footprints
is AMBIGUOUS; a detection that fits none is UNMATCHED. The engine never
forces a match when the evidence is insufficient.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import (
    AMBIGUOUS,
    MATCHED,
    NOT_VERIFIED,
    PARTIALLY_MATCHED,
    UNMATCHED,
    ComponentDetection,
    ComponentMatch,
    CoordinateTransform,
)

# A detection matches a footprint when the centre is within this distance.
MAX_POSITION_ERROR_MM = 3.0

# A detection matches when the size differs by at most this fraction.
MAX_SIZE_ERROR = 0.5

# A detection matches when the rotation differs by at most this angle.
MAX_ROTATION_ERROR_DEG = 30.0

# A second candidate within this margin of the best makes the match
# ambiguous.
AMBIGUITY_MARGIN = 0.15


@dataclass
class FootprintCandidate:
    """One KiCad footprint as the matcher sees it."""

    reference: str
    footprint: str = ""
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0
    rotation_deg: float = 0.0

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "footprint": self.footprint,
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
            "rotation_deg": round(self.rotation_deg, 2),
        }


@dataclass
class MatchResult:
    """Result of matching every detection to the footprints."""

    matches: list[ComponentMatch] = field(default_factory=list)
    status: str = NOT_VERIFIED
    matched_count: int = 0
    ambiguous_count: int = 0
    unmatched_count: int = 0

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "matched_count": self.matched_count,
            "ambiguous_count": self.ambiguous_count,
            "unmatched_count": self.unmatched_count,
            "matches": [m.to_dict() for m in self.matches],
        }


def _detection_center_mm(
    detection: ComponentDetection,
    transform: CoordinateTransform | None,
) -> tuple[float, float]:
    """Detection centre in PCB millimetres."""
    cx = detection.x_mm + detection.width_mm / 2.0
    cy = detection.y_mm + detection.height_mm / 2.0
    if transform is not None:
        return transform.image_to_pcb(cx, cy)
    return (cx, cy)


def _score(
    detection: ComponentDetection,
    candidate: FootprintCandidate,
    transform: CoordinateTransform | None,
) -> tuple[float, float, float]:
    """Score one detection against one footprint.

    Returns (position_error_mm, size_error, rotation_error_deg). The size
    error is the larger of the width and height relative differences.
    """
    cx, cy = _detection_center_mm(detection, transform)
    position_error = ((cx - candidate.x_mm) ** 2
                      + (cy - candidate.y_mm) ** 2) ** 0.5

    # Detection size in PCB millimetres: the transform scale applies.
    scale = 1.0
    if transform is not None:
        scale = (transform.scale_x + transform.scale_y) / 2.0
    det_w = detection.width_mm * scale
    det_h = detection.height_mm * scale
    size_error = 0.0
    if candidate.width_mm > 0 and candidate.height_mm > 0:
        width_error = abs(det_w - candidate.width_mm) / candidate.width_mm
        height_error = abs(det_h - candidate.height_mm) / candidate.height_mm
        size_error = max(width_error, height_error)

    rotation_error = abs(detection.rotation_deg - candidate.rotation_deg) % 360.0
    if rotation_error > 180.0:
        rotation_error = 360.0 - rotation_error
    return (position_error, size_error, rotation_error)


def match_components(
    detections: list[ComponentDetection],
    candidates: list[FootprintCandidate],
    transform: CoordinateTransform | None = None,
) -> MatchResult:
    """Match every detection to the best footprint candidate.

    A detection is MATCHED when exactly one candidate is within the
    position, size and rotation limits and no second candidate is close to
    the best score. Two close candidates make it AMBIGUOUS. No candidate
    makes it UNMATCHED.
    """
    result = MatchResult()
    if not detections or not candidates:
        result.status = NOT_VERIFIED
        return result

    used_references: set[str] = set()
    for detection in detections:
        scored = []
        for candidate in candidates:
            position, size, rotation = _score(detection, candidate, transform)
            if position > MAX_POSITION_ERROR_MM:
                continue
            if size > MAX_SIZE_ERROR:
                continue
            if rotation > MAX_ROTATION_ERROR_DEG:
                continue
            # A combined score: position dominates, size and rotation add.
            score = position + size * 2.0 + rotation / 90.0
            scored.append((score, position, size, rotation, candidate))

        if not scored:
            result.matches.append(ComponentMatch(
                detection_id=detection.detection_id,
                status=UNMATCHED,
                evidence=["no footprint within the matching limits"],
            ))
            result.unmatched_count += 1
            continue

        scored.sort(key=lambda item: item[0])
        best = scored[0]
        # A second candidate close to the best makes the match ambiguous.
        if len(scored) > 1:
            second = scored[1]
            if second[0] - best[0] < AMBIGUITY_MARGIN:
                result.matches.append(ComponentMatch(
                    detection_id=detection.detection_id,
                    reference=best[4].reference,
                    footprint=best[4].footprint,
                    position_error_mm=best[1],
                    size_error_mm=best[2],
                    rotation_error_deg=best[3],
                    confidence=0.4,
                    status=AMBIGUOUS,
                    evidence=[
                        f"two candidates close: {best[4].reference} "
                        f"and {second[4].reference}",
                    ],
                ))
                result.ambiguous_count += 1
                continue

        candidate = best[4]
        # A reference already used by another detection is a conflict.
        if candidate.reference in used_references:
            result.matches.append(ComponentMatch(
                detection_id=detection.detection_id,
                reference=candidate.reference,
                footprint=candidate.footprint,
                position_error_mm=best[1],
                size_error_mm=best[2],
                rotation_error_deg=best[3],
                confidence=0.3,
                status=AMBIGUOUS,
                evidence=[
                    f"{candidate.reference} already matched to another detection",
                ],
            ))
            result.ambiguous_count += 1
            continue

        used_references.add(candidate.reference)
        # Confidence: a small position error and a small size error.
        confidence = max(
            0.0,
            0.9 - best[1] / MAX_POSITION_ERROR_MM * 0.4 - best[2] * 0.2,
        )
        status = MATCHED if confidence >= 0.6 else PARTIALLY_MATCHED
        result.matches.append(ComponentMatch(
            detection_id=detection.detection_id,
            reference=candidate.reference,
            footprint=candidate.footprint,
            position_error_mm=best[1],
            size_error_mm=best[2],
            rotation_error_deg=best[3],
            confidence=confidence,
            status=status,
            evidence=[
                f"position error {best[1]:.2f} mm",
                f"size error {best[2] * 100:.0f} %",
                f"rotation error {best[3]:.1f} deg",
            ],
        ))
        if status == MATCHED:
            result.matched_count += 1

    if result.matched_count:
        result.status = "COMPLETED"
    elif result.ambiguous_count:
        result.status = "PARTIAL"
    else:
        result.status = "FAILED"
    return result


def candidates_from_model(model) -> list[FootprintCandidate]:
    """Build footprint candidates from a PCBAnalysisModel.

    The footprint size comes from the courtyard bounding box when the
    model has it; otherwise the candidate keeps a zero size and the size
    check is skipped for it.
    """
    candidates: list[FootprintCandidate] = []
    for fp in getattr(model, "footprints", []) or []:
        reference = str(fp.get("reference", ""))
        if not reference:
            continue
        x = fp.get("x_mm")
        y = fp.get("y_mm")
        if x is None or y is None:
            continue
        candidates.append(FootprintCandidate(
            reference=reference,
            footprint=str(fp.get("footprint", "") or fp.get("fpid", "")),
            x_mm=float(x),
            y_mm=float(y),
            width_mm=float(fp.get("courtyard_w_mm", 0.0) or 0.0),
            height_mm=float(fp.get("courtyard_h_mm", 0.0) or 0.0),
            rotation_deg=float(fp.get("rotation_deg", 0.0) or 0.0),
        ))
    return candidates
