"""Dataset importer (M25.1 Plan B).

Imports a dataset directory into the canonical schema. The importer
detects the annotation format from the directory layout:

  - YOLO: images/ + labels/ with .txt files, classes.txt or data.yaml
  - COCO: annotations.json + images/
  - VOC: JPEGImages/ + Annotations/ with .xml files

The original files are never modified: the importer only reads them.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .converters import (
    ConversionError,
    assign_class_ids,
    parse_coco,
    parse_voc_xml,
    parse_yolo_detection,
    parse_yolo_segmentation,
)
from .models import (
    SOURCE_UNKNOWN,
    Dataset,
    DatasetImage,
)
from .validation import SUPPORTED_IMAGE_FORMATS, read_image_size


@dataclass
class ImportResult:
    """Result of one import run."""

    dataset: Dataset | None = None
    format: str = ""
    errors: list[str] = field(default_factory=list)
    status: str = "COMPLETED"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "format": self.format,
            "errors": list(self.errors),
            "dataset": self.dataset.to_dict() if self.dataset else None,
        }


def _image_files(directory: Path) -> list[Path]:
    return sorted(
        path for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_FORMATS
    )


def _read_classes(root: Path) -> list[str]:
    """Read the class list from classes.txt or data.yaml."""
    classes_file = root / "classes.txt"
    if classes_file.is_file():
        return [
            line.strip() for line in
            classes_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    data_yaml = root / "data.yaml"
    if data_yaml.is_file():
        import yaml

        data = yaml.safe_load(data_yaml.read_text(encoding="utf-8")) or {}
        names = data.get("names") or []
        if isinstance(names, dict):
            return [str(names[key]) for key in sorted(names)]
        return [str(name) for name in names]
    return []


def import_yolo(
    root: Path,
    dataset_id: str,
    dataset_version: str = "1.0.0",
    source_type: str = SOURCE_UNKNOWN,
    license_name: str = "UNKNOWN",
    source_url: str = "",
) -> ImportResult:
    """Import a YOLO dataset directory."""
    result = ImportResult(format="yolo")
    root = Path(root)
    images_dir = root / "images"
    labels_dir = root / "labels"
    if not images_dir.is_dir():
        result.status = "FAILED"
        result.errors.append(f"No images directory in {root}.")
        return result

    classes = _read_classes(root)
    dataset = Dataset(
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        source_type=source_type,
        source_url=source_url,
        license=license_name,
        classes=classes,
        created_utc=datetime.now(timezone.utc).isoformat(),
        provenance=f"imported from {root}",
    )

    for index, image_path in enumerate(_image_files(images_dir), start=1):
        size = read_image_size(image_path)
        if size is None:
            result.errors.append(f"Cannot read {image_path.name}.")
            continue
        width, height = size
        image = DatasetImage(
            image_id=f"IMG_{index:06d}",
            file=str(image_path.relative_to(root)).replace("\\", "/"),
            width=width,
            height=height,
            board_id=image_path.stem,
        )
        label_path = labels_dir / f"{image_path.stem}.txt"
        if label_path.is_file():
            try:
                text = label_path.read_text(encoding="utf-8")
                first = next(
                    (line for line in text.splitlines() if line.strip()), ""
                )
                # A segmentation line has more than 5 fields.
                if len(first.split()) > 5:
                    image.annotations = parse_yolo_segmentation(
                        label_path, classes, width, height
                    )
                else:
                    image.annotations = parse_yolo_detection(
                        label_path, classes, width, height
                    )
            except ConversionError as exc:
                result.errors.append(str(exc))
        dataset.images.append(image)

    result.dataset = dataset
    if not dataset.images:
        result.status = "NOT_VERIFIED"
    return result


def import_coco(
    root: Path,
    dataset_id: str,
    dataset_version: str = "1.0.0",
    source_type: str = SOURCE_UNKNOWN,
    license_name: str = "UNKNOWN",
    source_url: str = "",
) -> ImportResult:
    """Import a COCO dataset directory."""
    result = ImportResult(format="coco")
    root = Path(root)
    json_path = root / "annotations.json"
    if not json_path.is_file():
        result.status = "FAILED"
        result.errors.append(f"No annotations.json in {root}.")
        return result

    try:
        classes, by_file = parse_coco(json_path)
    except ConversionError as exc:
        result.status = "FAILED"
        result.errors.append(str(exc))
        return result

    dataset = Dataset(
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        source_type=source_type,
        source_url=source_url,
        license=license_name,
        classes=classes,
        created_utc=datetime.now(timezone.utc).isoformat(),
        provenance=f"imported from {root}",
    )
    images_dir = root / "images"
    search_dir = images_dir if images_dir.is_dir() else root
    for index, image_path in enumerate(_image_files(search_dir), start=1):
        size = read_image_size(image_path)
        if size is None:
            result.errors.append(f"Cannot read {image_path.name}.")
            continue
        width, height = size
        relative = str(image_path.relative_to(root)).replace("\\", "/")
        dataset.images.append(DatasetImage(
            image_id=f"IMG_{index:06d}",
            file=relative,
            width=width,
            height=height,
            board_id=image_path.stem,
            annotations=by_file.get(image_path.name, []),
        ))
    result.dataset = dataset
    if not dataset.images:
        result.status = "NOT_VERIFIED"
    return result


def import_voc(
    root: Path,
    dataset_id: str,
    dataset_version: str = "1.0.0",
    source_type: str = SOURCE_UNKNOWN,
    license_name: str = "UNKNOWN",
    source_url: str = "",
) -> ImportResult:
    """Import a Pascal VOC dataset directory."""
    result = ImportResult(format="voc")
    root = Path(root)
    images_dir = root / "JPEGImages"
    annotations_dir = root / "Annotations"
    if not images_dir.is_dir() or not annotations_dir.is_dir():
        result.status = "FAILED"
        result.errors.append(
            f"VOC layout needs JPEGImages/ and Annotations/ in {root}."
        )
        return result

    classes: list[str] = []
    dataset = Dataset(
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        source_type=source_type,
        source_url=source_url,
        license=license_name,
        classes=classes,
        created_utc=datetime.now(timezone.utc).isoformat(),
        provenance=f"imported from {root}",
    )
    for index, image_path in enumerate(_image_files(images_dir), start=1):
        size = read_image_size(image_path)
        if size is None:
            result.errors.append(f"Cannot read {image_path.name}.")
            continue
        width, height = size
        image = DatasetImage(
            image_id=f"IMG_{index:06d}",
            file=str(image_path.relative_to(root)).replace("\\", "/"),
            width=width,
            height=height,
            board_id=image_path.stem,
        )
        xml_path = annotations_dir / f"{image_path.stem}.xml"
        if xml_path.is_file():
            try:
                image.annotations = assign_class_ids(
                    parse_voc_xml(xml_path), classes
                )
            except ConversionError as exc:
                result.errors.append(str(exc))
        dataset.images.append(image)

    dataset.classes = classes
    result.dataset = dataset
    if not dataset.images:
        result.status = "NOT_VERIFIED"
    return result


def detect_format(root: Path) -> str:
    """Detect the annotation format from the directory layout."""
    root = Path(root)
    if (root / "annotations.json").is_file():
        return "coco"
    if (root / "JPEGImages").is_dir() and (root / "Annotations").is_dir():
        return "voc"
    if (root / "images").is_dir():
        return "yolo"
    return ""


def import_dataset(
    root: Path,
    dataset_id: str,
    dataset_version: str = "1.0.0",
    source_type: str = SOURCE_UNKNOWN,
    license_name: str = "UNKNOWN",
    source_url: str = "",
    format_name: str = "",
) -> ImportResult:
    """Import a dataset directory, detecting the format when not given."""
    format_name = format_name or detect_format(root)
    if format_name == "yolo":
        return import_yolo(
            root, dataset_id, dataset_version, source_type,
            license_name, source_url,
        )
    if format_name == "coco":
        return import_coco(
            root, dataset_id, dataset_version, source_type,
            license_name, source_url,
        )
    if format_name == "voc":
        return import_voc(
            root, dataset_id, dataset_version, source_type,
            license_name, source_url,
        )
    result = ImportResult()
    result.status = "FAILED"
    result.errors.append(f"Cannot detect the format of {root}.")
    return result


def save_dataset(dataset: Dataset, path: Path) -> None:
    """Write the dataset manifest as JSON."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(dataset.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_dataset(path: Path) -> Dataset:
    """Read a dataset manifest written by save_dataset."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    from .models import Annotation, BoundingBox

    dataset = Dataset(
        dataset_id=data["dataset_id"],
        dataset_version=data.get("dataset_version", "1.0.0"),
        source_type=data.get("source_type", SOURCE_UNKNOWN),
        source_url=data.get("source_url", ""),
        license=data.get("license", "UNKNOWN"),
        classes=list(data.get("classes", [])),
        created_utc=data.get("created_utc", ""),
        provenance=data.get("provenance", ""),
    )
    for entry in data.get("images", []):
        image = DatasetImage(
            image_id=entry["image_id"],
            file=entry["file"],
            width=int(entry.get("width", 0)),
            height=int(entry.get("height", 0)),
            board_id=entry.get("board_id", ""),
            split=entry.get("split", ""),
            sha256=entry.get("sha256", ""),
        )
        for ann in entry.get("annotations", []):
            bbox = ann.get("bbox")
            image.annotations.append(Annotation(
                class_id=int(ann.get("class_id", -1)),
                class_name=ann.get("class_name", ""),
                bbox=(
                    BoundingBox(
                        x=float(bbox["x"]), y=float(bbox["y"]),
                        width=float(bbox["width"]),
                        height=float(bbox["height"]),
                    ) if bbox else None
                ),
                polygon=[
                    (float(p[0]), float(p[1]))
                    for p in ann.get("polygon", [])
                ],
                confidence=float(ann.get("confidence", 1.0)),
                kicad_reference=ann.get("kicad_reference", ""),
                footprint_id=ann.get("footprint_id", ""),
                source=ann.get("source", "imported"),
                verification=ann.get("verification", "UNVERIFIED"),
            ))
        dataset.images.append(image)
    return dataset
