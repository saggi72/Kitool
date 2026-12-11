"""Annotation format converters (M25.1 Plan B).

Converts YOLO detection, YOLO segmentation, COCO JSON and Pascal VOC XML
into the canonical Annotation model. A format that cannot be converted
reliably raises instead of silently dropping information.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from .models import (
    ANN_IMPORTED,
    Annotation,
    BoundingBox,
)


class ConversionError(ValueError):
    """Raised when an annotation file cannot be converted."""


def _read_text(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return Path(path).read_text(encoding="latin-1")


def parse_yolo_detection(
    label_path: Path,
    classes: list[str],
    image_width: int,
    image_height: int,
) -> list[Annotation]:
    """Parse a YOLO detection label file.

    Each line is ``class_id cx cy w h`` in normalized coordinates.
    """
    if image_width <= 0 or image_height <= 0:
        raise ConversionError("YOLO conversion needs the image size.")
    annotations: list[Annotation] = []
    for line_number, line in enumerate(
        _read_text(label_path).splitlines(), start=1
    ):
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 5:
            raise ConversionError(
                f"{label_path.name}:{line_number}: expected 5 fields, "
                f"got {len(parts)}."
            )
        try:
            class_id = int(parts[0])
            cx, cy, w, h = (float(v) for v in parts[1:])
        except ValueError as exc:
            raise ConversionError(
                f"{label_path.name}:{line_number}: {exc}"
            ) from exc
        if class_id < 0 or class_id >= len(classes):
            raise ConversionError(
                f"{label_path.name}:{line_number}: class id {class_id} "
                f"is outside the class list ({len(classes)} classes)."
            )
        annotations.append(Annotation(
            class_id=class_id,
            class_name=classes[class_id],
            bbox=BoundingBox(
                x=(cx - w / 2.0) * image_width,
                y=(cy - h / 2.0) * image_height,
                width=w * image_width,
                height=h * image_height,
            ),
            source=ANN_IMPORTED,
        ))
    return annotations


def parse_yolo_segmentation(
    label_path: Path,
    classes: list[str],
    image_width: int,
    image_height: int,
) -> list[Annotation]:
    """Parse a YOLO segmentation label file.

    Each line is ``class_id x1 y1 x2 y2 ...`` in normalized coordinates.
    The bounding box is derived from the polygon.
    """
    if image_width <= 0 or image_height <= 0:
        raise ConversionError("YOLO conversion needs the image size.")
    annotations: list[Annotation] = []
    for line_number, line in enumerate(
        _read_text(label_path).splitlines(), start=1
    ):
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 7 or len(parts) % 2 == 0:
            raise ConversionError(
                f"{label_path.name}:{line_number}: a segmentation line "
                "needs a class id and at least three points."
            )
        try:
            class_id = int(parts[0])
            values = [float(v) for v in parts[1:]]
        except ValueError as exc:
            raise ConversionError(
                f"{label_path.name}:{line_number}: {exc}"
            ) from exc
        if class_id < 0 or class_id >= len(classes):
            raise ConversionError(
                f"{label_path.name}:{line_number}: class id {class_id} "
                f"is outside the class list."
            )
        points = [
            (values[i] * image_width, values[i + 1] * image_height)
            for i in range(0, len(values), 2)
        ]
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        annotations.append(Annotation(
            class_id=class_id,
            class_name=classes[class_id],
            bbox=BoundingBox(
                x=min(xs), y=min(ys),
                width=max(xs) - min(xs), height=max(ys) - min(ys),
            ),
            polygon=points,
            source=ANN_IMPORTED,
        ))
    return annotations


def parse_coco(
    json_path: Path,
) -> tuple[list[str], dict[str, list[Annotation]]]:
    """Parse a COCO JSON file.

    Returns the class list and a mapping from file name to annotations.
    """
    try:
        data = json.loads(_read_text(json_path))
    except json.JSONDecodeError as exc:
        raise ConversionError(f"{json_path.name}: invalid JSON: {exc}") from exc

    categories = data.get("categories", [])
    if not categories:
        raise ConversionError(f"{json_path.name}: no categories.")
    class_by_id = {
        int(c["id"]): str(c["name"]) for c in categories
    }
    classes = [class_by_id[key] for key in sorted(class_by_id)]

    images = {int(i["id"]): i for i in data.get("images", [])}
    by_file: dict[str, list[Annotation]] = {}
    for entry in data.get("annotations", []):
        image = images.get(int(entry.get("image_id", -1)))
        if image is None:
            raise ConversionError(
                f"{json_path.name}: annotation refers to an unknown image."
            )
        class_id = int(entry.get("category_id", -1))
        if class_id not in class_by_id:
            raise ConversionError(
                f"{json_path.name}: unknown category id {class_id}."
            )
        bbox = entry.get("bbox") or []
        if len(bbox) != 4:
            raise ConversionError(
                f"{json_path.name}: annotation without a 4-value bbox."
            )
        by_file.setdefault(str(image.get("file_name", "")), []).append(
            Annotation(
                class_id=classes.index(class_by_id[class_id]),
                class_name=class_by_id[class_id],
                bbox=BoundingBox(
                    x=float(bbox[0]), y=float(bbox[1]),
                    width=float(bbox[2]), height=float(bbox[3]),
                ),
                source=ANN_IMPORTED,
            )
        )
    return classes, by_file


def parse_voc_xml(xml_path: Path) -> list[Annotation]:
    """Parse a Pascal VOC XML annotation file."""
    try:
        root = ET.fromstring(_read_text(xml_path))
    except ET.ParseError as exc:
        raise ConversionError(f"{xml_path.name}: invalid XML: {exc}") from exc

    annotations: list[Annotation] = []
    for obj in root.findall("object"):
        name = (obj.findtext("name") or "").strip()
        if not name:
            raise ConversionError(f"{xml_path.name}: object without a name.")
        box = obj.find("bndbox")
        if box is None:
            raise ConversionError(
                f"{xml_path.name}: object {name} without a bndbox."
            )
        try:
            xmin = float(box.findtext("xmin") or 0)
            ymin = float(box.findtext("ymin") or 0)
            xmax = float(box.findtext("xmax") or 0)
            ymax = float(box.findtext("ymax") or 0)
        except ValueError as exc:
            raise ConversionError(
                f"{xml_path.name}: object {name}: {exc}"
            ) from exc
        annotations.append(Annotation(
            class_id=-1,  # assigned when the class list is built
            class_name=name,
            bbox=BoundingBox(
                x=xmin, y=ymin,
                width=max(0.0, xmax - xmin),
                height=max(0.0, ymax - ymin),
            ),
            source=ANN_IMPORTED,
        ))
    return annotations


def assign_class_ids(
    annotations: list[Annotation],
    classes: list[str],
) -> list[Annotation]:
    """Fill the class id from the class name, adding new classes."""
    for annotation in annotations:
        if annotation.class_name not in classes:
            classes.append(annotation.class_name)
        annotation.class_id = classes.index(annotation.class_name)
    return annotations
