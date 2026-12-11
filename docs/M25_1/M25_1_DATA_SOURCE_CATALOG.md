# M25.1 Data Source Catalog — Final

**Ngày:** 2026-12-11
**Nguồn:** Verified qua HTTP request thật (xem `DATA_SOURCE_VERIFICATION.md`)

---

## 1. Tổng hợp nguồn theo mục đích

### Component Detection (ưu tiên cao nhất)

| Dataset | License | Images | Classes | URL |
|---|---|---|---|---|
| P-E-R-O/unified-pcb-components-24c | CC-BY-4.0 | 6,794 | 24 | https://huggingface.co/datasets/P-E-R-O/unified-pcb-components-24c |
| tutitata/PCB_COMPONENTS_LABELLED | UNKNOWN | ? | 17 | https://huggingface.co/datasets/tutitata/PCB_COMPONENTS_LABELLED |
| ParsaVictor/pcb-component-detection | other | 1K–10K | ? | https://huggingface.co/datasets/ParsaVictor/pcb-component-detection |
| LibreYOLO/printed-circuit-board | CC-BY-4.0 | 672 | 34 | https://huggingface.co/datasets/LibreYOLO/printed-circuit-board |
| wangshnegqi/pcb-component-detection-dataset-yolo | NOASSERTION | ? | ? | https://github.com/wangshnegqi/pcb-component-detection-dataset-yolo |
| olegofriendz/yolov8-pcb-detection | MIT | ? | ? | https://github.com/olegofriendz/yolov8-pcb-detection |

### Defect Inspection

| Dataset | License | Images | URL |
|---|---|---|---|
| Tanishjain9/industrial-pcb-defect-detection-dataset | MIT | ? | https://huggingface.co/datasets/Tanishjain9/industrial-pcb-defect-detection-dataset |
| RobotHuman/PCB_defect | MIT | 1,386 | https://huggingface.co/datasets/RobotHuman/PCB_defect |
| chinthysl/AXI_PCB_defect_detection | MIT | ? | https://github.com/chinthysl/AXI_PCB_defect_detection |
| VanillaHours/pcbDefectDetectionYOLO | MIT | ? | https://github.com/VanillaHours/pcbDefectDetectionYOLO |
| ParsaVictor/pcb-solder-defect-detection | other | ? | https://huggingface.co/datasets/ParsaVictor/pcb-solder-defect-detection |

### Segmentation

| Dataset | License | Images | URL |
|---|---|---|---|
| keremberke/pcb-defect-segmentation | UNKNOWN | 189 | https://huggingface.co/datasets/keremberke/pcb-defect-segmentation |

### Oriented Bounding Box

| Dataset | License | URL |
|---|---|---|
| IACA-Electronique/PCB-oriented-object-detection-for-Hailo | GPL-3.0 | https://github.com/IACA-Electronique/PCB-oriented-object-detection-for-Hailo |

---

## 2. Nguồn bị loại (license NONE)

| Dataset | Lý do |
|---|---|
| ismh16/PCBA-Dataset | Không có license |
| ajosegun/PCBQualityControl | Không có license |
| ChungKein4320/pcb-defect-detection-benchmark | Không có license |

---

## 3. Nguồn NOT_VERIFIED

| Nguồn | Lý do |
|---|---|
| DeepPCB, PCB-DSLR, HRIPCB, PKU-Market-PCB | URL 404 |
| FICS-PCB | Portal không truy cập |
| Roboflow Universe search | 403 |

---

## 4. Nguồn cần đăng ký

| Nguồn | URL | Yêu cầu |
|---|---|---|
| Roboflow Universe | https://universe.roboflow.com | Account + API key |
| Kaggle | https://www.kaggle.com/datasets | Account + terms |
| FICS-PCB | https://www.trust-hub.org | Academic registration |
| Mendeley Data | https://data.mendeley.com | Account |

---

## 5. Khuyến nghị

1. **Dùng ngay:** `P-E-R-O/unified-pcb-components-24c` (CC-BY-4.0, 6794 ảnh, split chống leakage)
2. **Smoke test:** `LibreYOLO/printed-circuit-board` (đã dùng, 672 ảnh)
3. **Defect:** `Tanishjain9/industrial-pcb-defect-detection-dataset` (MIT)
4. **Tránh:** mọi dataset license NONE
5. **Xác minh trước:** UNKNOWN, NOASSERTION, other
