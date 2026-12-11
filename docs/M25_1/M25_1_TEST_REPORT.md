# M25.1 Test Report — Final

**Ngày:** 2026-12-11

---

## 1. Tổng hợp

| Hạng mục | Giá trị |
|---|---|
| Full suite | **1545 passed** |
| Pyflakes | **0** |
| M25.1 tests mới | 91 |
| Thời gian chạy | ~8 phút |

---

## 2. Test files M25.1

| File | Số test | Nội dung |
|---|---|---|
| `test_m25_1_datasets.py` | 52 | Models, converters, importers, validation, split, registry, synthetic |
| `test_m25_1_training.py` | 39 | Config, backend, evaluation, registry, anomaly baseline, end-to-end |

---

## 3. Chi tiết test

### Datasets (52)

- Models: counts, validation, serialization (4)
- YOLO detection: parse, bad fields, bad class, no size (5)
- YOLO segmentation: parse, too few points (2)
- COCO: parse, no categories, unknown image (3)
- VOC: parse, no name (2)
- Class assignment (1)
- Importers: YOLO, COCO, VOC, detect format, unknown (8)
- Save/load roundtrip (1)
- Validation: valid, missing, dimension, box outside, degenerate, invalid class, dataset, duplicates, read size (9)
- Split: by board, deterministic, no leakage, empty, counts, to_dict (6)
- Registry: register, persists, update, get version, manifest hash (5)
- Synthetic: class from ref, render, generate, no footprints, roundtrip (5)

### Training (39)

- Config: validate backend/task, roundtrip, to_dict (4)
- Backend: baseline available, yolo available, train baseline, no annotations, yolo adapter, dispatch, unknown (7)
- Evaluation: IoU identical/disjoint/partial/none, classifier, no test split, anomaly, length mismatch (8)
- Registry: register, persists, invalid status, set status, unknown, validation decisions, min F1, sha256, to_dict (9)
- Anomaly: extract features, empty, fit, too few, score isolated, not fitted, detect, to_dict (8)
- End-to-end: train → evaluate → register (1)

---

## 4. Regression

- Tất cả M01–M25 tests pass
- Không có test cũ bị break
- `test_backend_yolo_not_installed` đổi thành `test_backend_yolo_available` (ultralytics đã cài)

---

## 5. Training smoke test (không phải unit test)

| Metric | Test split |
|---|---|
| mAP50 | 0.0397 |
| mAP50-95 | 0.0197 |
| Precision | 0.6822 |
| Recall | 0.0411 |

**Kết quả thật, không đạt production.** Chi tiết: `BASELINE_BENCHMARK.md`.

---

## 6. Warnings còn lại

- Không có pyflakes warning
- Không có test skip trong M25.1
- Dataset download không commit (gitignored)
