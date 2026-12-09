"""Image-to-PCB registration (M24.3).

Maps image pixels to KiCad PCB millimetres. The registration uses the board
boundary as the anchor: the board bounding box in the image is matched to
the board bounding box in the PCB data.

For a KiCad render the transform is a scale plus a translation: the render
is orthographic, so no perspective correction is needed. A photograph needs
perspective correction, which is out of scope for the first version: the
registration reports NOT_VERIFIED for a photograph without anchors.

The registration never forces an association: when the confidence is too
low the result is NOT_VERIFIED and the caller must not match components.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import (
    KIND_PHOTOGRAPH,
    KIND_RENDER,
    NOT_VERIFIED,
    BoardBoundary,
    CoordinateTransform,
    RegistrationResult,
)

# Minimum confidence to accept a registration.
MIN_CONFIDENCE = 0.5

# A board whose image size is below this is too small to register.
MIN_BOARD_PX = 20


@dataclass
class PCBBoardBox:
    """The board bounding box from the PCB data, in millimetres."""

    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0

    def to_dict(self) -> dict:
        return {
            "x_mm": round(self.x_mm, 4),
            "y_mm": round(self.y_mm, 4),
            "width_mm": round(self.width_mm, 4),
            "height_mm": round(self.height_mm, 4),
        }


def register_board(
    board_image: BoardBoundary,
    board_pcb: PCBBoardBox,
    image_kind: str = KIND_RENDER,
) -> RegistrationResult:
    """Register the image board box to the PCB board box.

    The transform is ``pcb = image * scale + offset``. The scale is the
    ratio of the PCB size to the image size; the offset maps the image
    board origin to the PCB board origin.

    A photograph without perspective correction is NOT_VERIFIED: the
    orthographic assumption does not hold.
    """
    if image_kind == KIND_PHOTOGRAPH:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason=(
                "A photograph needs perspective correction; "
                "only orthographic renders are registered."
            ),
        )

    if board_image.status == NOT_VERIFIED:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason="No board boundary in the image.",
        )

    if board_image.width_mm < MIN_BOARD_PX or board_image.height_mm < MIN_BOARD_PX:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason="The board in the image is too small to register.",
        )

    if board_pcb.width_mm <= 0 or board_pcb.height_mm <= 0:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason="The PCB board box has no size.",
        )

    scale_x = board_pcb.width_mm / board_image.width_mm
    scale_y = board_pcb.height_mm / board_image.height_mm
    # The two scales must agree: a render keeps the aspect ratio.
    scale_error = abs(scale_x - scale_y) / max(scale_x, scale_y)
    if scale_error > 0.05:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason=(
                f"Image and PCB aspect ratios differ by {scale_error * 100:.1f} %; "
                "the board boundary may be wrong."
            ),
            scale_error=scale_error,
        )

    transform = CoordinateTransform(
        scale_x=scale_x,
        scale_y=scale_y,
        offset_x_mm=board_pcb.x_mm - board_image.x_mm * scale_x,
        offset_y_mm=board_pcb.y_mm - board_image.y_mm * scale_y,
        rotation_deg=0.0,
        method="board_box_affine",
        status="SUGGESTED",
    )

    # Confidence: the board boundary confidence times the scale agreement.
    confidence = board_image.confidence * (1.0 - scale_error)
    status = "SUGGESTED" if confidence >= MIN_CONFIDENCE else NOT_VERIFIED
    return RegistrationResult(
        transform=transform,
        anchor_count=1,
        position_error_mm=0.0,
        rotation_error_deg=0.0,
        scale_error=scale_error,
        confidence=confidence,
        status=status,
        reason="" if status != NOT_VERIFIED else "Registration confidence too low.",
    )


def register_with_anchors(
    anchors: list[tuple[tuple[float, float], tuple[float, float]]],
    image_kind: str = KIND_RENDER,
) -> RegistrationResult:
    """Register with explicit anchor pairs: (image_px, pcb_mm).

    Two or more anchors give a scale and a translation; the residual of the
    anchors measures the registration error. One anchor gives a translation
    only, which is not enough for a scale: the result is NOT_VERIFIED.
    """
    if image_kind == KIND_PHOTOGRAPH:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason="A photograph needs perspective correction.",
        )
    if len(anchors) < 2:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason="At least two anchors are needed for a scale.",
            anchor_count=len(anchors),
        )

    # Least squares for scale and offset on each axis.
    image_points = [a[0] for a in anchors]
    pcb_points = [a[1] for a in anchors]
    scale_x, offset_x = _fit_axis([p[0] for p in image_points],
                                  [p[0] for p in pcb_points])
    scale_y, offset_y = _fit_axis([p[1] for p in image_points],
                                  [p[1] for p in pcb_points])
    if scale_x <= 0 or scale_y <= 0:
        return RegistrationResult(
            status=NOT_VERIFIED,
            reason="The anchors give a non-positive scale.",
            anchor_count=len(anchors),
        )

    # Residual: the distance between the mapped anchor and the real one.
    residuals = []
    for (ix, iy), (px, py) in anchors:
        mx = ix * scale_x + offset_x
        my = iy * scale_y + offset_y
        residuals.append(((mx - px) ** 2 + (my - py) ** 2) ** 0.5)
    position_error = sum(residuals) / len(residuals)

    transform = CoordinateTransform(
        scale_x=scale_x,
        scale_y=scale_y,
        offset_x_mm=offset_x,
        offset_y_mm=offset_y,
        method="anchor_least_squares",
        status="SUGGESTED",
    )
    # Confidence: more anchors and a small residual raise it.
    confidence = min(0.95, 0.5 + 0.1 * len(anchors) - position_error)
    confidence = max(0.0, confidence)
    status = "SUGGESTED" if confidence >= MIN_CONFIDENCE else NOT_VERIFIED
    return RegistrationResult(
        transform=transform,
        anchor_count=len(anchors),
        position_error_mm=position_error,
        scale_error=abs(scale_x - scale_y) / max(scale_x, scale_y),
        confidence=confidence,
        status=status,
        reason="" if status != NOT_VERIFIED else "Registration confidence too low.",
    )


def _fit_axis(image_values: list[float],
              pcb_values: list[float]) -> tuple[float, float]:
    """Least squares scale and offset for one axis."""
    n = len(image_values)
    mean_i = sum(image_values) / n
    mean_p = sum(pcb_values) / n
    numerator = sum(
        (i - mean_i) * (p - mean_p)
        for i, p in zip(image_values, pcb_values)
    )
    denominator = sum((i - mean_i) ** 2 for i in image_values)
    if denominator <= 1e-12:
        return (0.0, 0.0)
    scale = numerator / denominator
    offset = mean_p - scale * mean_i
    return (scale, offset)
