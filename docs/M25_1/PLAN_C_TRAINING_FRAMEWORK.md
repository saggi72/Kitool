# Plan C — Model Training & Evaluation Framework

**Ngày:** 2026-12-11
**Trạng thái:** Hoàn thành infrastructure (chưa train trên dữ liệu thật)

---

## 1. Kiến trúc

Package: `src/phase1/ml/training/`

| Module | Nội dung |
|---|---|
| `config.py` | TrainingConfig (YAML), backend/task validation |
| `backend.py` | Baseline (NumPy), YOLO adapter, torch adapter |
| `evaluation.py` | Detection metrics, IoU, anomaly metrics |
| `registry.py` | Model versioning, validation decision |
| `anomaly_baseline.py` | Placement anomaly features + z-score baseline |

---

## 2. Backends

| Backend | Trạng thái | Ghi chú |
|---|---|---|
| `baseline` | READY | NumPy nearest-centroid, CPU, không dependency |
| `yolo` | NOT_AVAILABLE | ultralytics chưa cài; adapter báo rõ |
| `torch` | NOT_AVAILABLE | torch chưa cài |

**Baseline backend** chứng minh pipeline end-to-end: dataset → train → model file → evaluate → register.

---

## 3. Training config

```yaml
run_id: R1
backend: baseline
task: detection
dataset_id: PCB_REAL_001
dataset_version: 1.0.0
classes: [resistor, capacitor, ic]
input_size: 640
batch_size: 8
epochs: 10
optimizer: adam
learning_rate: 0.001
device: cpu
seed: 42
output_dir: models/
```

Reproducible: cùng config + cùng dataset version → cùng run.

---

## 4. Evaluation metrics

### Detection

- Precision, Recall, F1
- Mean IoU
- True/false positives/negatives

### Anomaly

- Precision, Recall, F1
- False positive rate, False negative rate

**Tất cả metrics tính từ kết quả thật trên test split.** Không ước lượng.

---

## 5. Model registry

Mỗi model ghi:

- Model ID, version, architecture, backend
- Dataset ID + version
- Training config
- Metrics
- Test board IDs
- License
- File hash (SHA-256)
- Status: EXPERIMENTAL / TRAINED / VALIDATED / REJECTED / PRODUCTION_CANDIDATE

**VALIDATED** chỉ khi test F1 ≥ 0.5 (`MIN_VALIDATED_F1`).

---

## 6. Placement anomaly baseline

Features:

- Nearest-neighbor distance
- Local density
- Edge distance
- Isolated / crowded flags

Baseline: mean + std của feature vectors, z-score threshold 3.0.

**Không phân loại anomaly là electrical violation** — constraint engine vẫn authoritative.

---

## 7. CLI workflow (đề xuất)

```powershell
# Validate dataset
.venv\Scripts\python.exe -m phase1.cli ml-dataset validate --dataset D1

# Split dataset
.venv\Scripts\python.exe -m phase1.cli ml-dataset split --dataset D1

# Train
.venv\Scripts\python.exe -m phase1.cli ml-train --config configs/ml/detector.yaml

# Evaluate
.venv\Scripts\python.exe -m phase1.cli ml-evaluate --model M1

# Registry
.venv\Scripts\python.exe -m phase1.cli ml-registry list
```

**Trạng thái:** CLI commands NOT_IMPLEMENTED — hiện dùng Python API trực tiếp.

---

## 8. Tests

| File | Số test |
|---|---|
| `test_m25_1_training.py` | 39 |

---

## 9. Acceptance criteria

| Tiêu chí | Status |
|---|---|
| Training config reproducible | COMPLETE |
| Dataset versions recorded | COMPLETE |
| Training chạy trên sample dataset | COMPLETE (baseline) |
| Evaluation trên test split | COMPLETE |
| Metrics từ kết quả thật | COMPLETE |
| Model artifacts versioned | COMPLETE |
| CPU-only smoke tests | COMPLETE |
| Existing tests pass | COMPLETE (1545) |
| M24/M25 compatible | COMPLETE |

---

## 10. Giới hạn quan trọng

**MODEL TRAINING NOT YET VALIDATED ON REAL-WORLD DATA.**

- Baseline backend là smoke test, không phải detector thật
- YOLO/torch chưa cài → chưa train model thật
- Chưa có dataset thật download về
- Chưa có benchmark accuracy trên PCB thật

Để train model thật cần:

1. Cài `ultralytics` + `torch`
2. Download dataset (ví dụ `P-E-R-O/unified-pcb-components-24c`)
3. Convert sang YOLO format
4. Train với GPU (hoặc CPU chậm)
5. Evaluate trên test split
6. So sánh với baseline
