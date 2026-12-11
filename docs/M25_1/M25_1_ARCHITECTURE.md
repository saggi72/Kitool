# M25.1 Architecture — Final

**Ngày:** 2026-12-11

---

## 1. Tổng quan

M25.1 bổ sung lớp ML vào Kitool: dataset infrastructure + training framework.
Không thay thế KiCad geometry hay constraint engine.

---

## 2. Sơ đồ tích hợp

```
KiCad PCB
    ↓
PCB Data Adapter (pcb/review/data_analyzer.py)
    ↓
OpenCV Processing (vision/opencv_engine/)
    ↓
AI Component Detection (ml/training/ — YOLO)
    ↓
KiCad Component Matching (vision/component_match.py)
    ↓
Placement Anomaly Detection (ml/training/anomaly_baseline.py)
    ↓
Placement Feedback (pcb/placement_feedback/)
    ↓
Candidate Generation → Hard Constraint Validation → Ranking
    ↓
Human Review
```

---

## 3. Module mới

### `src/phase1/ml/datasets/`

| Module | Nội dung | Dòng |
|---|---|---|
| `models.py` | Dataset, DatasetImage, Annotation, BoundingBox | ~200 |
| `converters.py` | YOLO/COCO/VOC parsing | ~330 |
| `importer.py` | Import + save/load manifest | ~420 |
| `validation.py` | Validate + quarantine + duplicate | ~230 |
| `split.py` | Board-level split + leakage check | ~120 |
| `registry.py` | Dataset version registry | ~150 |
| `synthetic.py` | KiCad → synthetic dataset | ~230 |

### `src/phase1/ml/training/`

| Module | Nội dung | Dòng |
|---|---|---|
| `config.py` | TrainingConfig YAML | ~120 |
| `backend.py` | Baseline + YOLO adapter | ~200 |
| `evaluation.py` | Detection + anomaly metrics | ~200 |
| `registry.py` | Model versioning + validation | ~180 |
| `anomaly_baseline.py` | Placement anomaly features | ~250 |

---

## 4. Module tái sử dụng

| Module | Dùng cho |
|---|---|
| `vision/opencv_engine/` | Preprocessing cho unlabeled images |
| `pcb/review/data_analyzer.py` | Đọc footprint cho synthetic |
| `pcb/placement_feedback/` | Placement features |
| `cli.py` | Pattern CLI (chưa thêm ml commands) |

---

## 5. Data flow

### Import

```
Dataset directory (YOLO/COCO/VOC)
    ↓ detect_format()
    ↓ import_dataset()
Canonical Dataset (JSON manifest)
    ↓ validate_dataset()
ValidationReport (quarantine list)
    ↓ split_dataset()
SplitResult (board-level, seed)
    ↓ DatasetRegistry.register()
RegistryEntry (manifest hash)
```

### Training

```
Dataset + TrainingConfig
    ↓ train_model(backend)
TrainingResult (model file)
    ↓ evaluate_classifier()
DetectionMetrics (test split)
    ↓ validation_decision()
Status (TRAINED / VALIDATED)
    ↓ ModelRegistry.register()
ModelEntry (hash, metrics, status)
```

---

## 6. Nguyên tắc

1. **KiCad authoritative** — ML không thay thế geometry/connectivity/DRC
2. **Không bịa kết quả** — metrics từ test split thật
3. **Không xóa dữ liệu** — sample lỗi vào quarantine
4. **Split theo board** — không leakage
5. **License rõ ràng** — NONE = không dùng
6. **Provenance đầy đủ** — manifest hash, source URL
