# User Data Onboarding — M25.1

**Ngày:** 2026-12-11

---

## 1. Chuẩn bị thư mục

```
data/incoming/
├── images/           ← ảnh PCB thật (PNG/JPG/BMP/TIFF)
├── annotations/      ← file nhãn (YOLO/COCO/VOC)
├── metadata/         ← license, nguồn, board id
└── kicad_projects/   ← file .kicad_pcb/.kicad_sch tương ứng
```

---

## 2. Quy trình theo loại dữ liệu

### 2.1 Ảnh đã có nhãn

1. Copy ảnh vào `data/incoming/images/`
2. Copy nhãn vào `data/incoming/annotations/`
3. Tạo `data/incoming/metadata/license.txt` ghi license + nguồn
4. Chạy import:

```python
import sys
sys.path.insert(0, "src")
from phase1.ml.datasets import import_dataset, save_dataset

result = import_dataset(
    "data/incoming",
    dataset_id="PCB_REAL_001",
    source_type="real_photo",
    license_name="CC-BY-4.0",
    source_url="https://...",
)
if result.status == "COMPLETED":
    save_dataset(result.dataset, "data/catalog/PCB_REAL_001.json")
```

### 2.2 Ảnh chưa có nhãn

1. Copy ảnh vào `data/incoming/images/`
2. Chạy OpenCV detection để gợi ý nhãn:

```python
from phase1.vision.opencv_engine import (
    load_cv_image, detect_board_boundary, detect_component_regions,
)

image = load_cv_image("data/incoming/images/a.png")
board = detect_board_boundary(image)
regions = detect_component_regions(image, board)
# regions.regions → gợi ý bounding box
```

3. Review thủ công, sửa nhãn
4. Lưu thành YOLO format
5. Import như 2.1

### 2.3 KiCad project có geometry

1. Copy `.kicad_pcb` vào `data/incoming/kicad_projects/`
2. Sinh synthetic dataset:

```python
from phase1.pcb.review.data_analyzer import analyze_pcb
from phase1.ml.datasets import generate_synthetic_dataset

model = analyze_pcb("data/incoming/kicad_projects/board.kicad_pcb")
result = generate_synthetic_dataset(
    model.footprints, model.board,
    output_dir="data/synthetic/board_001",
    dataset_id="SYNTH_001",
    board_id="BOARD_001",
)
```

### 2.4 Ảnh thật + KiCad project khớp

1. Import ảnh thật (2.1)
2. Sinh synthetic từ KiCad (2.3)
3. Link qua `kicad_reference` trong annotation
4. Dùng synthetic để pretrain, real để fine-tune

### 2.5 Ảnh thật không có KiCad project

1. Import ảnh thật (2.1 hoặc 2.2)
2. Không có `kicad_reference` → annotation độc lập
3. Vẫn dùng được cho training detection

---

## 3. Validate dữ liệu

```python
from phase1.ml.datasets import load_dataset, validate_dataset

dataset = load_dataset("data/catalog/PCB_REAL_001.json")
report = validate_dataset(dataset, "data/incoming")
print(f"Valid: {report.valid}, Quarantine: {report.quarantine_count}")
for entry in report.quarantined:
    print(f"  {entry.image_id}: {entry.reason} - {entry.detail}")
```

---

## 4. Split dữ liệu

```python
from phase1.ml.datasets import split_dataset, check_leakage

result = split_dataset(dataset, seed=42)
print(result.image_counts)
print("Leakage:", check_leakage(dataset))
```

**Quan trọng:** split theo board id, không theo image. Ảnh cùng board không được ở 2 split.

---

## 5. Tạo dataset version mới

```python
from phase1.ml.datasets import DatasetRegistry

registry = DatasetRegistry("data/catalog/registry.json")
dataset.dataset_version = "1.1.0"
entry = registry.register(dataset, path="data/catalog/PCB_REAL_001.json")
print(f"Registered: {entry.dataset_id} v{entry.dataset_version}")
```

---

## 6. Retrain model

```python
from phase1.ml.training import (
    TrainingConfig, train_model, evaluate_classifier,
    ModelRegistry, ModelEntry, validation_decision, file_sha256,
)
from pathlib import Path
import json

config = TrainingConfig(
    run_id="R2",
    backend="baseline",  # hoặc "yolo" nếu đã cài ultralytics
    dataset_id="PCB_REAL_001",
    dataset_version="1.1.0",
    epochs=10,
)

result = train_model(dataset, config.run_id, Path("models"), backend=config.backend)
model = json.loads(Path(result.model_path).read_text(encoding="utf-8"))
metrics = evaluate_classifier(dataset, model, split="test")
status, reason = validation_decision(metrics.to_dict())

registry = ModelRegistry("data/catalog/models.json")
registry.register(ModelEntry(
    model_id="M2",
    backend=config.backend,
    dataset_id=config.dataset_id,
    dataset_version=config.dataset_version,
    metrics=metrics.to_dict(),
    model_file_hash=file_sha256(Path(result.model_path)),
    model_path=result.model_path,
    status=status,
))
```

---

## 7. So sánh model mới với baseline

```python
old = registry.get("M1")
new = registry.get("M2")
print(f"M1 F1: {old.metrics.get('f1')}")
print(f"M2 F1: {new.metrics.get('f1')}")
```

**Chỉ chấp nhận model mới nếu F1 cao hơn trên cùng test split.**

---

## 8. Checklist trước khi import

- [ ] Ảnh đúng format (PNG/JPG/BMP/TIFF)
- [ ] Nhãn đúng format (YOLO/COCO/VOC)
- [ ] License ghi rõ trong metadata
- [ ] Board id gán cho mỗi ảnh
- [ ] Không có ảnh trùng lặp
- [ ] Không có ảnh cùng board ở 2 split
- [ ] Validate pass (quarantine = 0 hoặc đã review)
