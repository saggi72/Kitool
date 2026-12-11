# Baseline Benchmark — M25.1

**Ngày:** 2026-12-11
**Trạng thái:** Smoke test hoàn thành — kết quả thật, không đạt production

---

## 1. Cấu hình training

| Tham số | Giá trị |
|---|---|
| Model | YOLOv8n (pretrained yolov8n.pt) |
| Dataset | LibreYOLO/printed-circuit-board (Roboflow 100) |
| License dataset | CC-BY-4.0 |
| Train / Val / Test | 548 / 80 / 44 ảnh |
| Classes | 34 |
| Epochs | 10 |
| Image size | 320 px |
| Batch | 16 |
| Device | CPU (i5-13420H, không GPU) |
| Seed | 42 |
| Thời gian train | ~25 phút |

---

## 2. Kết quả thật

### Validation split (trong lúc train)

| Metric | Giá trị |
|---|---|
| Precision | 0.536 |
| Recall | 0.063 |
| mAP50 | 0.057 |
| mAP50-95 | 0.029 |

### Test split (evaluation độc lập)

| Metric | Giá trị |
|---|---|
| **mAP50** | **0.0397** |
| **mAP50-95** | **0.0197** |
| **Precision** | **0.6822** |
| **Recall** | **0.0411** |

---

## 3. Phân tích trung thực

### Kết quả rất thấp — lý do:

1. **Chỉ 10 epochs** — YOLO thường cần 100–300 epochs để hội tụ
2. **imgsz 320** — PCB components nhỏ, 320px làm mất chi tiết; cần 640–1280
3. **CPU-only** — không thể train lâu; GPU sẽ nhanh hơn 10–50x
4. **YOLOv8n** — model nhỏ nhất, ít capacity cho 34 classes
5. **Class imbalance nặng** — nhiều class có 0 instance trong val/test
   (Battery, Button, Buzzer, Display, PS, Unknown Unlabeled, Zener Diode)
6. **Dataset nhỏ** — 548 ảnh train cho 34 classes là rất ít

### Precision cao (0.68) nhưng recall thấp (0.04)

Model học được một số class phổ biến (Capacitor, Resistor, IC) nhưng bỏ sót
phần lớn. Đây là hành vi điển hình của underfitting.

### Per-class (test split, một số class)

| Class | mAP50 |
|---|---|
| Switch | 0.088 |
| Capacitor | (thấp) |
| Resistor | 0.0002 |
| IC | (thấp) |
| Nhiều class | 0.0 |

---

## 4. Kết luận

**MODEL TRAINING NOT YET VALIDATED ON REAL-WORLD DATA.**

- Pipeline hoạt động end-to-end: dataset → train → model → evaluate → metrics thật
- Kết quả smoke test xác nhận infrastructure chạy đúng
- **Không đạt production accuracy** — cần train lâu hơn, ảnh lớn hơn, GPU

---

## 5. Đề xuất cải thiện

| Cải thiện | Tác động dự kiến |
|---|---|
| imgsz 640–1280 | Cao (PCB components nhỏ) |
| Epochs 100–300 | Cao |
| GPU (CUDA) | Tốc độ 10–50x |
| Dataset lớn hơn (P-E-R-O 6794 ảnh) | Cao |
| Class balancing / loại class hiếm | Trung bình |
| YOLOv8s/m thay vì n | Trung bình |

**Ước tính:** với GPU + 100 epochs + 640px + dataset 6794 ảnh, mAP50 có thể
đạt 0.5–0.8 (dựa trên benchmark công khai của Roboflow 100 PCB).

---

## 6. Artifacts

| File | Nội dung |
|---|---|
| `data/training_runs/pcb_yolov8n_cpu/weights/best.pt` | Model weights |
| `data/training_runs/pcb_yolov8n_cpu/evaluation.json` | Test metrics |
| `data/training_runs/pcb_yolov8n_cpu/results.csv` | Training curves |
| `data/datasets/libreyolo_pcb/` | Dataset (gitignored) |

**Lưu ý:** weights và dataset không commit (gitignored, quá lớn).
