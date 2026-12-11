"""Synthetic KiCad dataset generation (M25.1 Plan B7).

Generates training images from the KiCad PCB data: a top-down proxy
render of the courtyards plus the bounding boxes derived from the same
geometry. The annotation and the image come from one source, so they
cannot disagree.

The synthetic data is always marked ``source_type = synthetic_kicad`` and
never mixed with real photographs without keeping the source metadata.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .models import (
    ANN_KICAD,
    SOURCE_SYNTHETIC_KICAD,
    Annotation,
    BoundingBox,
    Dataset,
    DatasetImage,
)

# Pixels per millimetre in the synthetic render.
PX_PER_MM = 10

_BACKGROUND = (240, 240, 240)
_BOARD = (40, 80, 40)
_COMPONENT = (220, 220, 220)

# Component class from the reference prefix.
_PREFIX_CLASS = {
    "R": "resistor",
    "C": "capacitor",
    "L": "inductor",
    "D": "diode",
    "Q": "transistor",
    "U": "ic",
    "J": "connector",
    "SW": "switch",
    "F": "fuse",
    "Y": "crystal",
    "TP": "test_point",
    "H": "mounting_hole",
}


@dataclass
class SyntheticResult:
    """Result of one synthetic generation run."""

    dataset: Dataset | None = None
    images_written: int = 0
    errors: list[str] = field(default_factory=list)
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "images_written": self.images_written,
            "errors": list(self.errors),
            "dataset": self.dataset.to_dict() if self.dataset else None,
        }


def class_from_reference(reference: str) -> str:
    """Map a reference designator to a component class."""
    letters = "".join(ch for ch in reference if ch.isalpha()).upper()
    # Try the longest prefix first so SW and TP win over S and T.
    for prefix in sorted(_PREFIX_CLASS, key=len, reverse=True):
        if letters.startswith(prefix):
            return _PREFIX_CLASS[prefix]
    return "unknown"


def render_board(
    footprints: list[dict],
    board: dict,
) -> tuple[np.ndarray, dict[str, BoundingBox]]:
    """Render the board and return the image with the bounding boxes."""
    board_x = float(board.get("x_mm", 0.0))
    board_y = float(board.get("y_mm", 0.0))
    board_w = float(board.get("width_mm", 100.0) or 100.0)
    board_h = float(board.get("height_mm", 100.0) or 100.0)
    margin = 5.0

    width = max(50, int((board_w + 2 * margin) * PX_PER_MM))
    height = max(50, int((board_h + 2 * margin) * PX_PER_MM))
    image = np.full((height, width, 3), _BACKGROUND, dtype=np.uint8)

    def to_px(x_mm: float, y_mm: float) -> tuple[int, int]:
        return (
            int((x_mm - board_x + margin) * PX_PER_MM),
            int((y_mm - board_y + margin) * PX_PER_MM),
        )

    x0, y0 = to_px(board_x, board_y)
    x1, y1 = to_px(board_x + board_w, board_y + board_h)
    cv2.rectangle(image, (x0, y0), (x1, y1), _BOARD, -1)

    boxes: dict[str, BoundingBox] = {}
    for fp in footprints:
        reference = str(fp.get("reference", ""))
        if not reference:
            continue
        cx = float(fp.get("x_mm", 0.0))
        cy = float(fp.get("y_mm", 0.0))
        w = float(fp.get("courtyard_local_w_mm")
                  or fp.get("courtyard_w_mm") or 2.0)
        h = float(fp.get("courtyard_local_h_mm")
                  or fp.get("courtyard_h_mm") or 2.0)
        px0, py0 = to_px(cx - w / 2.0, cy - h / 2.0)
        px1, py1 = to_px(cx + w / 2.0, cy + h / 2.0)
        cv2.rectangle(image, (px0, py0), (px1, py1), _COMPONENT, -1)
        boxes[reference] = BoundingBox(
            x=float(px0), y=float(py0),
            width=float(px1 - px0), height=float(py1 - py0),
        )
    return image, boxes


def generate_synthetic_dataset(
    footprints: list[dict],
    board: dict,
    output_dir: Path,
    dataset_id: str = "SYNTH_KICAD_001",
    board_id: str = "BOARD_001",
    dataset_version: str = "1.0.0",
) -> SyntheticResult:
    """Generate one synthetic image with its annotations.

    The image is written to ``output_dir/images`` and the dataset manifest
    keeps the bounding boxes with the KiCad reference of every component.
    """
    result = SyntheticResult()
    output_dir = Path(output_dir)
    images_dir = output_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    image, boxes = render_board(footprints, board)
    if not boxes:
        result.status = "NOT_VERIFIED"
        result.errors.append("No footprint with a reference.")
        return result

    image_name = f"{board_id}.png"
    image_path = images_dir / image_name
    if not cv2.imwrite(str(image_path), image):
        result.status = "FAILED"
        result.errors.append(f"Cannot write {image_path}.")
        return result

    classes: list[str] = []
    annotations: list[Annotation] = []
    for reference, box in sorted(boxes.items()):
        class_name = class_from_reference(reference)
        if class_name not in classes:
            classes.append(class_name)
        annotations.append(Annotation(
            class_id=classes.index(class_name),
            class_name=class_name,
            bbox=box,
            kicad_reference=reference,
            source=ANN_KICAD,
            verification="VERIFIED",
        ))

    dataset = Dataset(
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        source_type=SOURCE_SYNTHETIC_KICAD,
        license="PROJECT_OWNED",
        classes=classes,
        provenance=f"synthetic render of {board_id}",
    )
    dataset.images.append(DatasetImage(
        image_id="IMG_000001",
        file=f"images/{image_name}",
        width=image.shape[1],
        height=image.shape[0],
        board_id=board_id,
        annotations=annotations,
    ))
    result.dataset = dataset
    result.images_written = 1
    return result
