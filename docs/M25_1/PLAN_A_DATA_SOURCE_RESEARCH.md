# Plan A — PCB Data Source Research

**Ngày:** 2026-12-11
**Trạng thái:** Hoàn thành (với giới hạn ghi nhận)

---

## 1. Phương pháp

Mọi nguồn trong tài liệu này được **verify bằng HTTP request thật**:

1. `tests/demo_circuits/verify_dataset_sources.py` — kiểm tra 15 URL ứng viên
2. `tests/demo_circuits/search_dataset_apis.py` — tìm qua GitHub Search API và Hugging Face API
3. `tests/demo_circuits/verify_candidates.py` — fetch metadata + README của 17 ứng viên hàng đầu

Kết quả thô lưu tại:

- `data/catalog/source_verification.json`
- `data/catalog/api_search_results.json`
- `data/catalog/candidate_details.json`

**Không có nguồn nào được bịa.** URL không tồn tại được ghi nhận là 404/NOT_VERIFIED.

---

## 2. Kết quả tìm kiếm

### 2.1 GitHub Search API (6 query, 40+ repo)

| Repo | Stars | License | Size | Loại |
|---|---|---|---|---|
| `chinthysl/AXI_PCB_defect_detection` | 64 | MIT | 4.2 MB | Defect detection |
| `ismh16/PCBA-Dataset` | 47 | NONE | 15.8 MB | PCBA dataset |
| `VanillaHours/pcbDefectDetectionYOLO` | 26 | MIT | 1.5 MB | Defect YOLO |
| `ajosegun/PCBQualityControl` | 9 | NONE | 69.4 MB | Quality control |
| `wangshnegqi/pcb-component-detection-dataset-yolo` | 5 | NOASSERTION | 140 MB | Component detection |
| `ChungKein4320/pcb-defect-detection-benchmark` | 5 | NONE | 17.9 MB | Benchmark |
| `olegofriendz/yolov8-pcb-detection` | 2 | MIT | 1.5 GB | Component detection |
| `IACA-Electronique/PCB-oriented-object-detection-for-Hailo` | 0 | GPL-3.0 | 2.2 MB | Oriented bbox |

### 2.2 Hugging Face API (4 query, 25+ dataset)

| Dataset | Downloads | License | Loại |
|---|---|---|---|
| `ParsaVictor/pcb-solder-defect-detection` | 3393 | other | Solder defect |
| `tutitata/PCB_COMPONENTS_LABELLED` | 2458 | UNKNOWN | Component (5/17 class) |
| `RobotHuman/PCB_defect` | 1486 | MIT | Defect (synthetic) |
| `LibreYOLO/printed-circuit-board` | 1316 | CC-BY-4.0 | Roboflow 100 PCB |
| `Tanishjain9/industrial-pcb-defect-detection-dataset` | 1020 | MIT | Industrial defect |
| `keremberke/pcb-defect-segmentation` | 882 | UNKNOWN | Segmentation |
| `ParsaVictor/pcb-component-detection` | 492 | other | Component detection |
| `P-E-R-O/unified-pcb-components-24c` | 209 | CC-BY-4.0 | 24-class unified |

---

## 3. Nguồn được đề xuất (verified chi tiết)

### 3.1 Component detection — `P-E-R-O/unified-pcb-components-24c`

**URL:** https://huggingface.co/datasets/P-E-R-O/unified-pcb-components-24c
**License:** CC-BY-4.0 (cho phép thương mại, cần attribution)
**Verified:** README fetch thành công

| Thuộc tính | Giá trị (từ README) |
|---|---|
| Tổng ảnh labeled | 6,794 (train 5,505 / val 644 / test 645) |
| Bounding boxes | 153,255 |
| Classes | 24 canonical |
| Format | YOLO |
| Chống leakage | MD5 + DCT pHash + Union-Find board-cluster isolation |
| Split isolation | Train∩Val = 0, Train∩Test = 0, Val∩Test = 0 |

**Đánh giá:** Nguồn tốt nhất cho component detection. License rõ ràng, split đã chống leakage, class harmonized.

### 3.2 Component detection — `tutitata/PCB_COMPONENTS_LABELLED`

**URL:** https://huggingface.co/datasets/tutitata/PCB_COMPONENTS_LABELLED
**License:** UNKNOWN (cần xác minh với tác giả)
**Verified:** README fetch thành công

| Thuộc tính | Giá trị |
|---|---|
| Dataset | 2 bộ: 17-class (pcb_final_v4) + 5-class tiled (pcb_5class_tiled) |
| Format | YOLO (train/valid) |
| Kèm theo | Trained weights |

**Đánh giá:** Class coverage tốt (17 class), nhưng license UNKNOWN → chỉ dùng để đánh giá, không dùng thương mại.

### 3.3 Component detection — `ParsaVictor/pcb-component-detection`

**URL:** https://huggingface.co/datasets/ParsaVictor/pcb-component-detection
**License:** other (research-use-mixed-sources)
**Verified:** README fetch thành công

| Thuộc tính | Giá trị |
|---|---|
| Size category | 1K < n < 10K |
| Format | YOLO |
| Classes | Resistors, capacitors, ICs, connectors... |

**Đánh giá:** Research use only (mixed sources). Phù hợp nghiên cứu, không thương mại.

### 3.4 Defect inspection — `keremberke/pcb-defect-segmentation`

**URL:** https://huggingface.co/datasets/keremberke/pcb-defect-segmentation
**License:** UNKNOWN (Roboflow source)
**Verified:** README fetch thành công

| Thuộc tính | Giá trị |
|---|---|
| Classes | dry_joint, incorrect_installation, pcb_damage, short_circuit |
| Images | train 128 / valid 25 / test 36 |
| Format | Segmentation (Roboflow export) |

**Đánh giá:** Nhỏ nhưng có segmentation mask. Phù hợp test pipeline segmentation.

### 3.5 Defect inspection — `RobotHuman/PCB_defect`

**URL:** https://huggingface.co/datasets/RobotHuman/PCB_defect
**License:** MIT
**Verified:** README fetch thành công

| Thuộc tính | Giá trị |
|---|---|
| Images | 1,386 |
| Defect types | 6 (missing_hole, mouse_bite, open_circuit, short, spur, spurious_copper) |
| Format | Pascal VOC XML |
| Nguồn gốc | **Synthetic** — chụp template board rồi chèn defect bằng Photoshop |

**Đánh giá:** License MIT tốt, nhưng **defect là synthetic** — không đại diện defect thật. Dùng để test pipeline, không dùng để claim real-world accuracy.

### 3.6 Roboflow 100 — `LibreYOLO/printed-circuit-board`

**URL:** https://huggingface.co/datasets/LibreYOLO/printed-circuit-board
**License:** CC-BY-4.0
**Verified:** README fetch thành công

| Thuộc tính | Giá trị |
|---|---|
| Splits | train 548 / validation 80 / test 44 |
| Nguồn | Roboflow 100 benchmark |
| Format | YOLO |

**Đánh giá:** Nhỏ, license tốt, phù hợp smoke test.

---

## 4. Nguồn bị loại

| Nguồn | Lý do |
|---|---|
| `DeepPCB` (URL đoán) | 404 — URL không tồn tại |
| `PCB-DSLR` (URL đoán) | 404 |
| `HRIPCB` (URL đoán) | 404 |
| `PKU-Market-PCB` (URL đoán) | 404 |
| `FICS-PCB` (trust-hub.org) | NOT_VERIFIED — không truy cập được |
| Roboflow Universe search | 403 — cần JavaScript/registration |
| `ismh16/PCBA-Dataset` | License NONE — không rõ quyền sử dụng |
| `ajosegun/PCBQualityControl` | License NONE |
| `ChungKein4320/pcb-defect-detection-benchmark` | License NONE |

---

## 5. Nguồn cần đăng ký / thủ công

| Nguồn | Yêu cầu |
|---|---|
| Roboflow Universe | Đăng ký tài khoản, một số dataset cần API key |
| Kaggle datasets | Đăng ký tài khoản, chấp nhận terms |
| FICS-PCB (trust-hub.org) | Đăng ký học thuật |
| Mendeley Data | Một số cần đăng ký |

---

## 6. Phân loại theo mục đích

### Category A — Component detection

| Nguồn | Ưu tiên |
|---|---|
| `P-E-R-O/unified-pcb-components-24c` | **1** (CC-BY-4.0, 6794 ảnh, 24 class) |
| `tutitata/PCB_COMPONENTS_LABELLED` | 2 (17 class, license UNKNOWN) |
| `ParsaVictor/pcb-component-detection` | 3 (research only) |
| `wangshnegqi/pcb-component-detection-dataset-yolo` | 4 (140 MB, license NOASSERTION) |

### Category B — Component segmentation

| Nguồn | Ưu tiên |
|---|---|
| `keremberke/pcb-defect-segmentation` | 1 (có mask, nhỏ) |
| `ajosegun/PCBQualityControl` | 2 (69 MB, license NONE) |

### Category C — Defect inspection

| Nguồn | Ưu tiên |
|---|---|
| `Tanishjain9/industrial-pcb-defect-detection-dataset` | 1 (MIT, 1020 dl) |
| `RobotHuman/PCB_defect` | 2 (MIT, nhưng synthetic) |
| `chinthysl/AXI_PCB_defect_detection` | 3 (MIT, 64 stars) |

### Category D — Layout understanding

**Không tìm thấy dataset công khai** cho PCB layout understanding với annotation component grouping. Đây là khoảng trống — Kitool có thể tự sinh từ KiCad (Plan B7).

### Category E — Real-world photographs

Các dataset trên đều là ảnh chụp thật (trừ `RobotHuman/PCB_defect` là synthetic defect). Chưa tìm thấy dataset ảnh chụp PCB assembled với đa dạng góc/ánh sáng.

---

## 7. Kết luận

- **Verified:** 17 nguồn với metadata thật từ API
- **Đề xuất chính:** `P-E-R-O/unified-pcb-components-24c` (CC-BY-4.0, tốt nhất)
- **Khoảng trống:** Layout understanding dataset, real-world assembled PCB photographs đa dạng
- **Cần owner cung cấp:** Ảnh PCB thật của project + KiCad source tương ứng

**Giới hạn:** Không download dataset nào trong Plan A. Chỉ verify sự tồn tại và metadata.
