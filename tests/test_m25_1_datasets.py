"""M25.1 Plan B tests: dataset infrastructure."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.ml.datasets import (  # noqa: E402
    ANN_KICAD,
    SOURCE_REAL_PHOTO,
    SOURCE_SYNTHETIC_KICAD,
    Annotation,
    BoundingBox,
    ConversionError,
    Dataset,
    DatasetImage,
    DatasetRegistry,
    assign_class_ids,
    check_leakage,
    class_from_reference,
    dataset_manifest_hash,
    detect_format,
    find_duplicates,
    generate_synthetic_dataset,
    import_coco,
    import_dataset,
    import_voc,
    import_yolo,
    load_dataset,
    parse_coco,
    parse_voc_xml,
    parse_yolo_detection,
    parse_yolo_segmentation,
    read_image_size,
    render_board,
    save_dataset,
    split_dataset,
    validate_dataset,
    validate_image,
)


def _write_image(path: Path, width=100, height=80):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[10:40, 10:40] = 255
    cv2.imwrite(str(path), image)
    return path


# --- models ---------------------------------------------------------------

def test_dataset_counts():
    dataset = Dataset(dataset_id="D1", classes=["r", "c"])
    dataset.images.append(DatasetImage(
        image_id="I1", file="a.png",
        annotations=[Annotation(class_id=0, class_name="r")],
    ))
    assert dataset.image_count == 1
    assert dataset.annotation_count == 1


def test_dataset_invalid_source():
    with pytest.raises(ValueError, match="source type"):
        Dataset(dataset_id="D1", source_type="BOGUS")


def test_dataset_to_dict():
    data = Dataset(dataset_id="D1").to_dict()
    assert data["schema_version"] == 1
    assert data["dataset_id"] == "D1"


def test_bbox_area():
    box = BoundingBox(x=0, y=0, width=10, height=5)
    assert box.area == 50


# --- YOLO conversion ------------------------------------------------------

def test_parse_yolo_detection(tmp_path):
    label = tmp_path / "a.txt"
    label.write_text("0 0.5 0.5 0.2 0.2\n1 0.25 0.25 0.1 0.1\n")
    annotations = parse_yolo_detection(label, ["r", "c"], 100, 100)
    assert len(annotations) == 2
    assert annotations[0].class_name == "r"
    assert annotations[0].bbox.x == pytest.approx(40.0)
    assert annotations[0].bbox.width == pytest.approx(20.0)


def test_parse_yolo_detection_bad_fields(tmp_path):
    label = tmp_path / "a.txt"
    label.write_text("0 0.5 0.5\n")
    with pytest.raises(ConversionError, match="5 fields"):
        parse_yolo_detection(label, ["r"], 100, 100)


def test_parse_yolo_detection_bad_class(tmp_path):
    label = tmp_path / "a.txt"
    label.write_text("5 0.5 0.5 0.2 0.2\n")
    with pytest.raises(ConversionError, match="class id"):
        parse_yolo_detection(label, ["r"], 100, 100)


def test_parse_yolo_detection_no_size(tmp_path):
    label = tmp_path / "a.txt"
    label.write_text("0 0.5 0.5 0.2 0.2\n")
    with pytest.raises(ConversionError, match="image size"):
        parse_yolo_detection(label, ["r"], 0, 0)


def test_parse_yolo_segmentation(tmp_path):
    label = tmp_path / "a.txt"
    label.write_text("0 0.1 0.1 0.3 0.1 0.3 0.3 0.1 0.3\n")
    annotations = parse_yolo_segmentation(label, ["r"], 100, 100)
    assert len(annotations) == 1
    assert len(annotations[0].polygon) == 4
    assert annotations[0].bbox.x == pytest.approx(10.0)


def test_parse_yolo_segmentation_too_few_points(tmp_path):
    label = tmp_path / "a.txt"
    label.write_text("0 0.1 0.1 0.3 0.1\n")
    with pytest.raises(ConversionError, match="three points"):
        parse_yolo_segmentation(label, ["r"], 100, 100)


# --- COCO conversion ------------------------------------------------------

def test_parse_coco(tmp_path):
    data = {
        "categories": [{"id": 1, "name": "resistor"}],
        "images": [{"id": 1, "file_name": "a.png", "width": 100,
                    "height": 80}],
        "annotations": [
            {"image_id": 1, "category_id": 1, "bbox": [10, 10, 20, 20]},
        ],
    }
    path = tmp_path / "annotations.json"
    path.write_text(json.dumps(data))
    classes, by_file = parse_coco(path)
    assert classes == ["resistor"]
    assert len(by_file["a.png"]) == 1
    assert by_file["a.png"][0].bbox.width == 20


def test_parse_coco_no_categories(tmp_path):
    path = tmp_path / "annotations.json"
    path.write_text(json.dumps({"images": [], "annotations": []}))
    with pytest.raises(ConversionError, match="no categories"):
        parse_coco(path)


def test_parse_coco_unknown_image(tmp_path):
    data = {
        "categories": [{"id": 1, "name": "r"}],
        "images": [],
        "annotations": [
            {"image_id": 9, "category_id": 1, "bbox": [0, 0, 1, 1]},
        ],
    }
    path = tmp_path / "annotations.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ConversionError, match="unknown image"):
        parse_coco(path)


# --- VOC conversion -------------------------------------------------------

def test_parse_voc_xml(tmp_path):
    xml = """<annotation>
      <object><name>resistor</name>
        <bndbox><xmin>10</xmin><ymin>20</ymin>
        <xmax>30</xmax><ymax>40</ymax></bndbox>
      </object>
    </annotation>"""
    path = tmp_path / "a.xml"
    path.write_text(xml)
    annotations = parse_voc_xml(path)
    assert len(annotations) == 1
    assert annotations[0].class_name == "resistor"
    assert annotations[0].bbox.width == 20


def test_parse_voc_xml_no_name(tmp_path):
    xml = "<annotation><object><bndbox/></object></annotation>"
    path = tmp_path / "a.xml"
    path.write_text(xml)
    with pytest.raises(ConversionError, match="without a name"):
        parse_voc_xml(path)


def test_assign_class_ids():
    annotations = [
        Annotation(class_id=-1, class_name="r"),
        Annotation(class_id=-1, class_name="c"),
        Annotation(class_id=-1, class_name="r"),
    ]
    classes: list[str] = []
    assign_class_ids(annotations, classes)
    assert classes == ["r", "c"]
    assert annotations[0].class_id == 0
    assert annotations[1].class_id == 1


# --- importers ------------------------------------------------------------

def test_import_yolo(tmp_path):
    root = tmp_path / "ds"
    _write_image(root / "images" / "a.png")
    (root / "labels").mkdir()
    (root / "labels" / "a.txt").write_text("0 0.5 0.5 0.2 0.2\n")
    (root / "classes.txt").write_text("resistor\n")
    result = import_yolo(root, "D1", source_type=SOURCE_REAL_PHOTO)
    assert result.status == "COMPLETED"
    assert result.dataset.image_count == 1
    assert result.dataset.classes == ["resistor"]
    assert result.dataset.images[0].annotations[0].class_name == "resistor"


def test_import_yolo_no_images_dir(tmp_path):
    result = import_yolo(tmp_path, "D1")
    assert result.status == "FAILED"


def test_import_coco(tmp_path):
    root = tmp_path / "ds"
    _write_image(root / "images" / "a.png")
    data = {
        "categories": [{"id": 1, "name": "resistor"}],
        "images": [{"id": 1, "file_name": "a.png", "width": 100,
                    "height": 80}],
        "annotations": [
            {"image_id": 1, "category_id": 1, "bbox": [10, 10, 20, 20]},
        ],
    }
    (root / "annotations.json").write_text(json.dumps(data))
    result = import_coco(root, "D1")
    assert result.status == "COMPLETED"
    assert result.dataset.image_count == 1


def test_import_voc(tmp_path):
    root = tmp_path / "ds"
    _write_image(root / "JPEGImages" / "a.png")
    (root / "Annotations").mkdir()
    (root / "Annotations" / "a.xml").write_text(
        "<annotation><object><name>resistor</name>"
        "<bndbox><xmin>10</xmin><ymin>10</ymin>"
        "<xmax>30</xmax><ymax>30</ymax></bndbox></object></annotation>"
    )
    result = import_voc(root, "D1")
    assert result.status == "COMPLETED"
    assert result.dataset.classes == ["resistor"]


def test_detect_format_yolo(tmp_path):
    (tmp_path / "images").mkdir()
    assert detect_format(tmp_path) == "yolo"


def test_detect_format_coco(tmp_path):
    (tmp_path / "annotations.json").write_text("{}")
    assert detect_format(tmp_path) == "coco"


def test_detect_format_voc(tmp_path):
    (tmp_path / "JPEGImages").mkdir()
    (tmp_path / "Annotations").mkdir()
    assert detect_format(tmp_path) == "voc"


def test_detect_format_unknown(tmp_path):
    assert detect_format(tmp_path) == ""


def test_import_dataset_unknown_format(tmp_path):
    result = import_dataset(tmp_path, "D1")
    assert result.status == "FAILED"


# --- save and load --------------------------------------------------------

def test_save_load_roundtrip(tmp_path):
    dataset = Dataset(
        dataset_id="D1", classes=["r"],
        source_type=SOURCE_REAL_PHOTO, license="MIT",
    )
    dataset.images.append(DatasetImage(
        image_id="I1", file="a.png", width=100, height=80,
        board_id="B1",
        annotations=[Annotation(
            class_id=0, class_name="r",
            bbox=BoundingBox(x=1, y=2, width=3, height=4),
        )],
    ))
    path = tmp_path / "manifest.json"
    save_dataset(dataset, path)
    loaded = load_dataset(path)
    assert loaded.dataset_id == "D1"
    assert loaded.image_count == 1
    assert loaded.images[0].annotations[0].bbox.width == 3


# --- validation -----------------------------------------------------------

def test_validate_image_valid(tmp_path):
    _write_image(tmp_path / "a.png")
    image = DatasetImage(image_id="I1", file="a.png", width=100, height=80)
    assert validate_image(image, tmp_path) is None


def test_validate_image_missing(tmp_path):
    image = DatasetImage(image_id="I1", file="missing.png")
    entry = validate_image(image, tmp_path)
    assert entry.reason == "MISSING_FILE"


def test_validate_image_dimension_mismatch(tmp_path):
    _write_image(tmp_path / "a.png", 100, 80)
    image = DatasetImage(image_id="I1", file="a.png", width=50, height=50)
    entry = validate_image(image, tmp_path)
    assert entry.reason == "DIMENSION_MISMATCH"


def test_validate_image_box_outside(tmp_path):
    _write_image(tmp_path / "a.png", 100, 80)
    image = DatasetImage(
        image_id="I1", file="a.png", width=100, height=80,
        annotations=[Annotation(
            class_id=0, class_name="r",
            bbox=BoundingBox(x=90, y=10, width=30, height=10),
        )],
    )
    entry = validate_image(image, tmp_path)
    assert entry.reason == "BOX_OUTSIDE_IMAGE"


def test_validate_image_degenerate_box(tmp_path):
    _write_image(tmp_path / "a.png", 100, 80)
    image = DatasetImage(
        image_id="I1", file="a.png", width=100, height=80,
        annotations=[Annotation(
            class_id=0, class_name="r",
            bbox=BoundingBox(x=10, y=10, width=0.1, height=0.1),
        )],
    )
    entry = validate_image(image, tmp_path)
    assert entry.reason == "DEGENERATE_BOX"


def test_validate_image_invalid_class(tmp_path):
    _write_image(tmp_path / "a.png", 100, 80)
    image = DatasetImage(
        image_id="I1", file="a.png", width=100, height=80,
        annotations=[Annotation(class_id=-1, class_name="r")],
    )
    entry = validate_image(image, tmp_path)
    assert entry.reason == "INVALID_CLASS_ID"


def test_validate_dataset(tmp_path):
    _write_image(tmp_path / "a.png")
    dataset = Dataset(dataset_id="D1")
    dataset.images.append(
        DatasetImage(image_id="I1", file="a.png", width=100, height=80)
    )
    dataset.images.append(DatasetImage(image_id="I2", file="missing.png"))
    report = validate_dataset(dataset, tmp_path)
    assert report.checked == 2
    assert report.valid == 1
    assert report.quarantine_count == 1


def test_find_duplicates(tmp_path):
    _write_image(tmp_path / "a.png")
    _write_image(tmp_path / "b.png")
    dataset = Dataset(dataset_id="D1")
    dataset.images.append(DatasetImage(image_id="I1", file="a.png"))
    dataset.images.append(DatasetImage(image_id="I2", file="b.png"))
    duplicates = find_duplicates(dataset.images, tmp_path)
    assert len(duplicates) == 1


def test_read_image_size(tmp_path):
    _write_image(tmp_path / "a.png", 120, 90)
    assert read_image_size(tmp_path / "a.png") == (120, 90)


def test_read_image_size_unsupported(tmp_path):
    path = tmp_path / "a.xyz"
    path.write_bytes(b"data")
    assert read_image_size(path) is None


# --- splitting ------------------------------------------------------------

def _dataset_with_boards(boards: dict[str, int]) -> Dataset:
    dataset = Dataset(dataset_id="D1")
    index = 0
    for board, count in boards.items():
        for _ in range(count):
            index += 1
            dataset.images.append(DatasetImage(
                image_id=f"I{index}", file=f"{index}.png", board_id=board,
            ))
    return dataset


def test_split_by_board():
    dataset = _dataset_with_boards({"B1": 3, "B2": 3, "B3": 3, "B4": 3})
    result = split_dataset(dataset, seed=42)
    assert result.status == "COMPLETED"
    # Every image of one board shares one split.
    by_board: dict[str, set[str]] = {}
    for image in dataset.images:
        by_board.setdefault(image.board_id, set()).add(image.split)
    assert all(len(splits) == 1 for splits in by_board.values())


def test_split_deterministic():
    dataset1 = _dataset_with_boards({"B1": 2, "B2": 2, "B3": 2})
    dataset2 = _dataset_with_boards({"B1": 2, "B2": 2, "B3": 2})
    result1 = split_dataset(dataset1, seed=7)
    result2 = split_dataset(dataset2, seed=7)
    assert result1.board_assignments == result2.board_assignments


def test_split_no_leakage():
    dataset = _dataset_with_boards({"B1": 2, "B2": 2, "B3": 2, "B4": 2})
    split_dataset(dataset, seed=42)
    assert check_leakage(dataset) == []


def test_split_empty():
    result = split_dataset(Dataset(dataset_id="D1"))
    assert result.status == "NOT_VERIFIED"


def test_split_counts():
    dataset = _dataset_with_boards({"B1": 1, "B2": 1, "B3": 1, "B4": 1,
                                    "B5": 1, "B6": 1, "B7": 1, "B8": 1,
                                    "B9": 1, "B10": 1})
    result = split_dataset(dataset, seed=42)
    total = sum(result.image_counts.values())
    assert total == 10


def test_split_to_dict():
    dataset = _dataset_with_boards({"B1": 1, "B2": 1})
    data = split_dataset(dataset).to_dict()
    assert data["schema_version"] == 1
    assert "board_assignments" in data


# --- registry -------------------------------------------------------------

def test_registry_register(tmp_path):
    registry = DatasetRegistry(tmp_path / "registry.json")
    dataset = Dataset(dataset_id="D1", dataset_version="1.0.0")
    entry = registry.register(dataset)
    assert entry.dataset_id == "D1"
    assert entry.manifest_hash


def test_registry_persists(tmp_path):
    path = tmp_path / "registry.json"
    registry = DatasetRegistry(path)
    registry.register(Dataset(dataset_id="D1"))
    reloaded = DatasetRegistry(path)
    assert reloaded.get("D1") is not None


def test_registry_update(tmp_path):
    registry = DatasetRegistry(tmp_path / "registry.json")
    registry.register(Dataset(dataset_id="D1", dataset_version="1.0.0"))
    registry.register(Dataset(dataset_id="D1", dataset_version="1.0.0"))
    assert len(registry.list()) == 1


def test_registry_get_version(tmp_path):
    registry = DatasetRegistry(tmp_path / "registry.json")
    registry.register(Dataset(dataset_id="D1", dataset_version="1.0.0"))
    registry.register(Dataset(dataset_id="D1", dataset_version="2.0.0"))
    assert registry.get("D1", "2.0.0").dataset_version == "2.0.0"


def test_manifest_hash_changes():
    dataset1 = Dataset(dataset_id="D1")
    dataset2 = Dataset(dataset_id="D1")
    dataset2.images.append(DatasetImage(image_id="I1", file="a.png"))
    assert dataset_manifest_hash(dataset1) != dataset_manifest_hash(dataset2)


# --- synthetic ------------------------------------------------------------

def test_class_from_reference():
    assert class_from_reference("R1") == "resistor"
    assert class_from_reference("C12") == "capacitor"
    assert class_from_reference("U3") == "ic"
    assert class_from_reference("SW1") == "switch"
    assert class_from_reference("TP2") == "test_point"
    assert class_from_reference("X9") == "unknown"


def test_render_board():
    footprints = [
        {"reference": "U1", "x_mm": 20.0, "y_mm": 20.0,
         "courtyard_local_w_mm": 8.0, "courtyard_local_h_mm": 6.0},
        {"reference": "R1", "x_mm": 35.0, "y_mm": 20.0,
         "courtyard_local_w_mm": 3.0, "courtyard_local_h_mm": 2.0},
    ]
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 50.0, "height_mm": 40.0}
    image, boxes = render_board(footprints, board)
    assert image.ndim == 3
    assert set(boxes) == {"U1", "R1"}
    assert boxes["U1"].width > boxes["R1"].width


def test_generate_synthetic_dataset(tmp_path):
    footprints = [
        {"reference": "U1", "x_mm": 20.0, "y_mm": 20.0,
         "courtyard_local_w_mm": 8.0, "courtyard_local_h_mm": 6.0},
        {"reference": "R1", "x_mm": 35.0, "y_mm": 20.0,
         "courtyard_local_w_mm": 3.0, "courtyard_local_h_mm": 2.0},
    ]
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 50.0, "height_mm": 40.0}
    result = generate_synthetic_dataset(footprints, board, tmp_path)
    assert result.status == "COMPLETED"
    assert result.images_written == 1
    assert result.dataset.source_type == SOURCE_SYNTHETIC_KICAD
    assert result.dataset.image_count == 1
    annotations = result.dataset.images[0].annotations
    assert len(annotations) == 2
    assert all(a.source == ANN_KICAD for a in annotations)
    assert all(a.verification == "VERIFIED" for a in annotations)
    assert (tmp_path / "images" / "BOARD_001.png").is_file()


def test_generate_synthetic_no_footprints(tmp_path):
    result = generate_synthetic_dataset([], {}, tmp_path)
    assert result.status == "NOT_VERIFIED"


def test_synthetic_roundtrip(tmp_path):
    """The synthetic dataset validates and splits."""
    footprints = [
        {"reference": "U1", "x_mm": 20.0, "y_mm": 20.0,
         "courtyard_local_w_mm": 8.0, "courtyard_local_h_mm": 6.0},
    ]
    board = {"x_mm": 0.0, "y_mm": 0.0, "width_mm": 50.0, "height_mm": 40.0}
    result = generate_synthetic_dataset(footprints, board, tmp_path)
    report = validate_dataset(result.dataset, tmp_path)
    assert report.valid == 1
    assert report.quarantine_count == 0
