# REMARK — Train PCB Component Detector on Another Machine

**Mục đích:** Chạy training YOLO trên máy khác (có GPU) để đạt kết quả tốt hơn smoke test CPU hiện tại (mAP50 0.040).

**Ngày tạo:** 2026-12-11
**Nguồn:** Kitool M25.1 — baseline smoke test trên CPU

---

## 1. Kết quả hiện tại (máy này, CPU)

| Metric | Test split |
|---|---|
| mAP50 | 0.0397 |
| mAP50-95 | 0.0197 |
| Precision | 0.6822 |
| Recall | 0.0411 |

**Lý do thấp:** 10 epochs, 320px, CPU, YOLOv8n, dataset nhỏ (548 ảnh train).

---

## 2. Yêu cầu máy mới

| Thành phần | Tối thiểu | Khuyến nghị |
|---|---|---|
| GPU | NVIDIA 6GB VRAM | RTX 3060 12GB+ |
| CUDA | 11.8+ | 12.1+ |
| RAM | 16 GB | 32 GB |
| Disk | 20 GB trống | 50 GB |
| Python | 3.10+ | 3.12 |

---

## 3. Cài đặt (copy-paste)

```bash
# 1. Clone repo
git clone <repo-url> kitool
cd kitool

# 2. Tạo venv
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux:
source .venv/bin/activate

# 3. Cài PyTorch với CUDA (chọn đúng CUDA version)
# CUDA 12.1:
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
# CUDA 11.8:
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118

# 4. Cài ultralytics + dependencies
pip install ultralytics huggingface_hub

# 5. Kiểm tra GPU
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

---

## 4. Tải dataset

```bash
python tests/demo_circuits/download_pcb_dataset.py
```

Dataset: `LibreYOLO/printed-circuit-board` (672 ảnh, 34 classes, CC-BY-4.0)
Tải về: `data/datasets/libreyolo_pcb/`

**Sửa data.yaml path** (script tự sửa nếu chạy đúng, nếu không):

```yaml
path: /absolute/path/to/data/datasets/libreyolo_pcb
train: train/images
val: valid/images
test: test/images
```

---

## 5. Train (cấu hình đề xuất cho GPU)

Sửa `tests/demo_circuits/train_pcb_yolo.py`:

```python
results = model.train(
    data=str(data_yaml),
    epochs=100,          # 10 → 100
    imgsz=640,           # 320 → 640
    batch=16,            # giữ hoặc tăng 32 nếu VRAM đủ
    device=0,            # "cpu" → 0 (GPU đầu tiên)
    workers=8,
    project=str(RUNS),
    name="pcb_yolov8n_gpu",
    seed=42,
    exist_ok=True,
    patience=30,         # early stopping
)
```

Chạy:

```bash
python tests/demo_circuits/train_pcb_yolo.py
```

**Thời gian ước tính trên RTX 3060:** 30–60 phút cho 100 epochs.

---

## 6. Evaluate

Sửa `tests/demo_circuits/evaluate_pcb_yolo.py`:

```python
WEIGHTS = RUNS / "pcb_yolov8n_gpu" / "weights" / "best.pt"
OUT = RUNS / "pcb_yolov8n_gpu" / "evaluation.json"
```

Và trong `model.val(...)`:

```python
metrics = model.val(
    data=str(DATA / "data.yaml"),
    split="test",
    imgsz=640,           # khớp lúc train
    batch=16,
    device=0,            # GPU
    ...
)
```

Chạy:

```bash
python tests/demo_circuits/evaluate_pcb_yolo.py
```

---

## 7. Kết quả kỳ vọng

Dựa trên benchmark công khai Roboflow 100 PCB:

| Cấu hình | mAP50 kỳ vọng |
|---|---|
| 10 epochs, 320px, CPU (hiện tại) | 0.04 |
| 100 epochs, 640px, GPU, YOLOv8n | 0.4–0.6 |
| 200 epochs, 640px, GPU, YOLOv8s | 0.6–0.75 |
| 300 epochs, 1280px, GPU, YOLOv8m | 0.7–0.85 |

**Lưu ý:** đây là ước tính từ benchmark công khai, không phải cam kết.

---

## 8. Dataset lớn hơn (tùy chọn)

Nếu muốn kết quả cao hơn, dùng `P-E-R-O/unified-pcb-components-24c` (6794 ảnh, CC-BY-4.0):

```python
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="P-E-R-O/unified-pcb-components-24c",
    repo_type="dataset",
    local_dir="data/datasets/pero_pcb",
)
```

Dataset này đã có split chống leakage (board-cluster isolation).

---

## 9. Gửi kết quả về

Sau khi train xong, gửi lại:

1. `data/training_runs/<run_name>/evaluation.json` — metrics thật
2. `data/training_runs/<run_name>/results.csv` — training curves
3. `data/training_runs/<run_name>/weights/best.pt` — model weights (nếu chia sẻ được)
4. Thông tin máy: GPU model, VRAM, thời gian train

---

## 10. Tích hợp vào Kitool sau khi có model

Model đã train có thể dùng trong M24 pipeline:

```python
from ultralytics import YOLO
from phase1.vision.opencv_engine import load_cv_image

model = YOLO("data/training_runs/pcb_yolov8n_gpu/weights/best.pt")
image = load_cv_image("output/renders/power_module-matched.png")
results = model(image)
# results[0].boxes → bounding boxes + classes + confidence
```

Kết hợp với KiCad matching hiện có để xác nhận component.

---

## 11. Checklist

- [ ] GPU CUDA hoạt động (`torch.cuda.is_available()` = True)
- [ ] Dataset tải đủ (672 ảnh)
- [ ] data.yaml path đúng absolute
- [ ] Train 100 epochs, 640px, device=0
- [ ] Evaluate trên test split
- [ ] Gửi evaluation.json + results.csv
- [ ] So sánh với baseline CPU (mAP50 0.040)

---

**File liên quan trong repo:**

- `tests/demo_circuits/download_pcb_dataset.py` — tải dataset
- `tests/demo_circuits/train_pcb_yolo.py` — train
- `tests/demo_circuits/evaluate_pcb_yolo.py` — evaluate
- `docs/M25_1/BASELINE_BENCHMARK.md` — kết quả hiện tại
- `docs/M25_1/USER_DATA_ONBOARDING.md` — thêm dữ liệu mới
