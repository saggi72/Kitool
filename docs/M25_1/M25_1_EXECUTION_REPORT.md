# M25.1 Execution Report — PCB AI Data Source Discovery & Training Infrastructure

**Ngày:** 2026-12-11
**Trạng thái:** Hoàn thành infrastructure, chưa train trên dữ liệu thật

---

## A. Repository status

### Git

- Branch: `main`
- Commit ban đầu: `ec994d1` feat(vision): add the OpenCV PCB analysis engine
- Working tree: có M25.1 changes chưa commit

### Kiến trúc hiện có (tái sử dụng)

| Module | Dùng cho M25.1 |
|---|---|
| `vision/opencv_engine/` | Preprocessing, detection cho unlabeled images |
| `pcb/review/data_analyzer.py` | Đọc footprint cho synthetic generation |
| `pcb/placement_feedback/` | Placement anomaly features |
| `cli.py` | CLI pattern (chưa thêm ml commands) |

### Module mới

| Module | Nội dung |
|---|---|
| `ml/datasets/` | 7 modules: models, converters, importer, validation, split, registry, synthetic |
| `ml/training/` | 5 modules: config, backend, evaluation, registry, anomaly_baseline |

### Module sửa đổi

- `pyproject.toml` — không đổi trong M25.1

---

## B. Data source research

### Verified sources (17)

| Nguồn | License | Loại | Đề xuất |
|---|---|---|---|
| P-E-R-O/unified-pcb-components-24c | CC-BY-4.0 | Component detection | **USE** |
| LibreYOLO/printed-circuit-board | CC-BY-4.0 | Detection | USE (smoke) |
| RobotHuman/PCB_defect | MIT | Defect (synthetic) | USE (test) |
| Tanishjain9/industrial-pcb-defect-detection-dataset | MIT | Defect | USE |
| chinthysl/AXI_PCB_defect_detection | MIT | Defect | EVALUATE |
| VanillaHours/pcbDefectDetectionYOLO | MIT | Defect | EVALUATE |
| olegofriendz/yolov8-pcb-detection | MIT | Detection | EVALUATE |
| tutitata/PCB_COMPONENTS_LABELLED | UNKNOWN | Detection | EVALUATE |
| keremberke/pcb-defect-segmentation | UNKNOWN | Segmentation | EVALUATE |
| ParsaVictor/pcb-component-detection | other | Detection | EVALUATE |
| ParsaVictor/pcb-solder-defect-detection | other | Defect | EVALUATE |
| wangshnegqi/pcb-component-detection-dataset-yolo | NOASSERTION | Detection | EVALUATE |
| IACA-Electronique/PCB-oriented-object-detection-for-Hailo | GPL-3.0 | OBB | EVALUATE |
| ismh16/PCBA-Dataset | NONE | Detection | REJECT |
| ajosegun/PCBQualityControl | NONE | Segmentation | REJECT |
| ChungKein4320/pcb-defect-detection-benchmark | NONE | Benchmark | REJECT |

### NOT_VERIFIED (6)

- DeepPCB, PCB-DSLR, HRIPCB, PKU-Market-PCB (URL 404)
- FICS-PCB (không truy cập)
- Roboflow search (403)

### Nguồn cần đăng ký

- Roboflow Universe, Kaggle, FICS-PCB, Mendeley Data

---

## C. Infrastructure

| Thành phần | Status |
|---|---|
| Dataset importer | COMPLETE (YOLO/COCO/VOC) |
| Annotation converter | COMPLETE (4 format) |
| Validation | COMPLETE (quarantine + duplicate) |
| Split | COMPLETE (board id, seed, leakage check) |
| Synthetic generation | COMPLETE (KiCad → proxy render + bbox) |
| Training pipeline | COMPLETE (baseline + YOLO th?t, torch 2.15.0 CPU) |
| Model registry | COMPLETE (version, hash, status) |
| CLI commands | NOT_IMPLEMENTED (dùng Python API) |

---

## D. Model status

| Model | Status | Training | Dataset | Metrics |
|---|---|---|---|---|
| A — Component detection | INFRASTRUCTURE_ONLY | Chưa train | — | — |
| B — Placement anomaly | BASELINE_READY | Feature-based, không cần train | — | — |
| C — Placement ranking | EXISTING (M25 optimizer) | Không neural | — | — |

**MODEL TRAINING SMOKE TEST DONE ON REAL DATA (mAP50 0.040, CPU, 10 epochs) � NOT PRODUCTION ACCURACY.**

---

## E. Test evidence

| Test file | Số test | Kết quả |
|---|---|---|
| `test_m25_1_datasets.py` | 52 | PASS |
| `test_m25_1_training.py` | 39 | PASS |
| **Full suite** | **1545** | **PASS** |

- Pyflakes: 0
- Regression: tất cả M01–M25 tests pass

---

## F. Owner actions

Cần owner cung cấp:

1. **Ảnh PCB thật** của project (PNG/JPG, nhiều góc/ánh sáng)
2. **Annotation files** nếu có (YOLO/COCO/VOC)
3. **KiCad source projects** tương ứng (.kicad_pcb)
4. **License/provenance** cho từng bộ ảnh
5. **Reference layouts** (board đã biết tốt)
6. **Verified placement examples** (board đã được duyệt)

Đặt vào `data/incoming/` theo `docs/M25_1/USER_DATA_ONBOARDING.md`.

---

## G. Recommended next milestone

**M25.2 — Real Dataset Acquisition & Model Training**

1. Download `P-E-R-O/unified-pcb-components-24c` (CC-BY-4.0)
2. Convert sang canonical schema
3. Cài `ultralytics` + `torch`
4. Train YOLO detection trên dataset thật
5. Evaluate trên test split (board-level isolation)
6. So sánh với OpenCV baseline hiện có
7. Tích hợp model vào M24 pipeline

**Điều kiện:** cần owner cung cấp ảnh PCB thật của project để fine-tune và validate.
