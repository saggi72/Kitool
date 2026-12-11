# Plan B — Unified PCB Dataset Infrastructure

**Ngày:** 2026-12-11
**Trạng thái:** Hoàn thành

---

## 1. Kiến trúc

Package: `src/phase1/ml/datasets/`

| Module | Nội dung |
|---|---|
| `models.py` | Canonical schema: Dataset, DatasetImage, Annotation, BoundingBox |
| `converters.py` | YOLO detection/segmentation, COCO JSON, Pascal VOC XML |
| `importer.py` | Import YOLO/COCO/VOC, detect format, save/load manifest |
| `validation.py` | Image validation, quarantine, duplicate detection |
| `split.py` | Deterministic split by board id, leakage check |
| `registry.py` | Dataset version registry, manifest hash |
| `synthetic.py` | Synthetic KiCad dataset generation |

---

## 2. Canonical schema

```json
{
  "dataset_id": "PCB_REAL_001",
  "dataset_version": "1.0.0",
  "source_type": "real_photo",
  "license": "CC-BY-4.0",
  "classes": ["resistor", "capacitor", "ic"],
  "images": [
    {
      "image_id": "IMG_000001",
      "file": "images/a.png",
      "width": 1920,
      "height": 1080,
      "board_id": "BOARD_001",
      "split": "train",
      "annotations": [
        {
          "class_id": 0,
          "class_name": "resistor",
          "bbox": {"x": 10, "y": 20, "width": 30, "height": 15},
          "polygon": [],
          "confidence": 1.0,
          "kicad_reference": "R1",
          "source": "kicad",
          "verification": "VERIFIED"
        }
      ]
    }
  ]
}
```

**Nguyên tắc:** annotation độc lập với KiCad identity; link qua `kicad_reference` tường minh.

---

## 3. Format hỗ trợ

| Format | Detection | Segmentation | Ghi chú |
|---|---|---|---|
| YOLO detection | ✅ | — | `class cx cy w h` normalized |
| YOLO segmentation | — | ✅ | `class x1 y1 x2 y2 ...` |
| COCO JSON | ✅ | — | categories + images + annotations |
| Pascal VOC XML | ✅ | — | object + bndbox |
| Custom JSON | — | — | NOT_IMPLEMENTED |
| CSV metadata | — | — | NOT_IMPLEMENTED |

Format không convert được → raise `ConversionError`, không silently drop.

---

## 4. Validation

Kiểm tra:

- File tồn tại, format hỗ trợ, ảnh corrupt
- Dimensions hợp lệ, khớp metadata
- Class id hợp lệ
- Bounding box không degenerate, không ngoài ảnh
- Duplicate images (SHA-256)

**Không xóa dữ liệu:** sample lỗi vào `quarantine` list với lý do.

---

## 5. Splitting

- Split theo **board id**, không theo image
- Deterministic với seed
- Mặc định 70/20/10
- `check_leakage()` phát hiện board xuất hiện nhiều split

---

## 6. Synthetic KiCad generation

`generate_synthetic_dataset()`:

- Render top-down proxy từ courtyard
- Bounding box từ cùng geometry → không thể lệch
- `source_type = synthetic_kicad`
- `source = kicad`, `verification = VERIFIED`
- Class từ reference prefix (R→resistor, C→capacitor, U→ic...)

---

## 7. Tests

| File | Số test |
|---|---|
| `test_m25_1_datasets.py` | 52 |

**Full suite:** 1545 passed, pyflakes 0.

---

## 8. Acceptance criteria

| Tiêu chí | Status |
|---|---|
| Import sample dataset | COMPLETE (YOLO/COCO/VOC) |
| Validate images và labels | COMPLETE |
| Convert annotation formats | COMPLETE |
| Identify duplicates | COMPLETE (SHA-256) |
| Reproducible splits | COMPLETE (seed + board id) |
| Preserve provenance | COMPLETE (manifest hash) |
| Accept future user data | COMPLETE (importer generic) |
| Unit + integration tests | COMPLETE (52) |
| Không modify input files | COMPLETE (read-only) |
