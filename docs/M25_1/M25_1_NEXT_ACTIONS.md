# M25.1 Next Actions — Final

**Ngày:** 2026-12-11

---

## 1. Việc cần owner cung cấp

| Hạng mục | Mô tả | Đặt vào |
|---|---|---|
| Ảnh PCB thật | PNG/JPG, nhiều góc/ánh sáng | `data/incoming/images/` |
| Annotation files | YOLO/COCO/VOC nếu có | `data/incoming/annotations/` |
| KiCad projects | .kicad_pcb tương ứng | `data/incoming/kicad_projects/` |
| License/provenance | Nguồn gốc từng bộ ảnh | `data/incoming/metadata/` |
| Reference layouts | Board đã biết tốt | `data/incoming/metadata/` |
| Verified placements | Board đã được duyệt | `data/incoming/metadata/` |

Quy trình: `docs/M25_1/USER_DATA_ONBOARDING.md`

---

## 2. Việc kỹ thuật tiếp theo

### M25.2 — Real Dataset Acquisition & Model Training

| Bước | Nội dung | Điều kiện |
|---|---|---|
| 1 | Download P-E-R-O/unified-pcb-components-24c (6794 ảnh) | Network |
| 2 | Convert sang canonical schema | Importer có sẵn |
| 3 | Train YOLO trên GPU (100 epochs, 640px) | GPU |
| 4 | Evaluate trên test split | Model |
| 5 | So sánh với OpenCV baseline | Metrics |
| 6 | Tích hợp model vào M24 pipeline | Model |

**Ước tính:** mAP50 0.4–0.6 với GPU + 100 epochs + 640px.

### M25.3 — CLI Commands

Thêm vào `cli.py`:

```powershell
phase1 ml-dataset validate --dataset D1
phase1 ml-dataset split --dataset D1
phase1 ml-train --config configs/ml/detector.yaml
phase1 ml-evaluate --model M1
phase1 ml-registry list
```

**Trạng thái:** NOT_IMPLEMENTED — hiện dùng Python API.

### M25.4 — Model Integration

Tích hợp YOLO model vào M24:

```python
from ultralytics import YOLO
from phase1.vision.opencv_engine import load_cv_image

model = YOLO("weights/best.pt")
image = load_cv_image("render.png")
results = model(image)
# Kết hợp với KiCad matching
```

---

## 3. Giới hạn hiện tại

| Giới hạn | Status |
|---|---|
| Model chưa đạt production accuracy | mAP50 0.040 (smoke test) |
| Chưa có GPU để train lâu | CPU-only |
| Chưa có ảnh PCB thật của owner | Chờ owner |
| CLI commands chưa có | Python API |
| OCR đọc reference text | NOT_IMPLEMENTED |
| Pad detection chi tiết | PARTIALLY_COMPLETE |

---

## 4. Khuyến nghị milestone

**M25.2 — Real Dataset Acquisition & Model Training**

Lý do:
1. Infrastructure đã sẵn sàng (Plan B + C)
2. Dataset tốt nhất đã xác định (P-E-R-O, CC-BY-4.0)
3. Cần GPU để đạt kết quả thật
4. Owner cần cung cấp ảnh PCB thật để fine-tune

**Điều kiện bắt đầu:** owner cung cấp ảnh PCB thật + GPU available.
