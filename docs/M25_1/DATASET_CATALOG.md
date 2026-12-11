# Dataset Catalog — M25.1

**Ngày:** 2026-12-11
**Nguồn dữ liệu:** `data/catalog/candidate_details.json` (verified qua API)

---

## 1. Bảng catalog đầy đủ

| ID | Dataset | Source | URL | Type | Images | Annotation | License | Commercial | Access | Kitool | Rec |
|---|---|---|---|---|---|---|---|---|---|---|---|
| DS-101 | P-E-R-O/unified-pcb-components-24c | HF | https://huggingface.co/datasets/P-E-R-O/unified-pcb-components-24c | Detection | 6,794 | YOLO | CC-BY-4.0 | Yes (attribution) | Public | Direct | **USE** |
| DS-102 | tutitata/PCB_COMPONENTS_LABELLED | HF | https://huggingface.co/datasets/tutitata/PCB_COMPONENTS_LABELLED | Detection | UNKNOWN | YOLO | UNKNOWN | Unclear | Public | Direct | EVALUATE |
| DS-103 | ParsaVictor/pcb-component-detection | HF | https://huggingface.co/datasets/ParsaVictor/pcb-component-detection | Detection | 1K–10K | YOLO | other (research) | Research only | Public | Direct | EVALUATE |
| DS-104 | LibreYOLO/printed-circuit-board | HF | https://huggingface.co/datasets/LibreYOLO/printed-circuit-board | Detection | 672 | YOLO | CC-BY-4.0 | Yes | Public | Direct | USE (smoke) |
| DS-105 | keremberke/pcb-defect-segmentation | HF | https://huggingface.co/datasets/keremberke/pcb-defect-segmentation | Segmentation | 189 | Masks | UNKNOWN | Unclear | Public | Convertible | EVALUATE |
| DS-106 | RobotHuman/PCB_defect | HF | https://huggingface.co/datasets/RobotHuman/PCB_defect | Detection | 1,386 | VOC XML | MIT | Yes | Public | Convertible | USE (synthetic) |
| DS-107 | Tanishjain9/industrial-pcb-defect-detection-dataset | HF | https://huggingface.co/datasets/Tanishjain9/industrial-pcb-defect-detection-dataset | Detection | UNKNOWN | YOLO | MIT | Yes | Public | Direct | USE |
| DS-108 | ParsaVictor/pcb-solder-defect-detection | HF | https://huggingface.co/datasets/ParsaVictor/pcb-solder-defect-detection | Detection | UNKNOWN | YOLO | other | Research only | Public | Direct | EVALUATE |
| DS-109 | wangshnegqi/pcb-component-detection-dataset-yolo | GitHub | https://github.com/wangshnegqi/pcb-component-detection-dataset-yolo | Detection | UNKNOWN | YOLO | NOASSERTION | Unclear | Public | Direct | EVALUATE |
| DS-110 | olegofriendz/yolov8-pcb-detection | GitHub | https://github.com/olegofriendz/yolov8-pcb-detection | Detection | UNKNOWN | YOLO | MIT | Yes | Public | Direct | EVALUATE |
| DS-111 | chinthysl/AXI_PCB_defect_detection | GitHub | https://github.com/chinthysl/AXI_PCB_defect_detection | Detection | UNKNOWN | YOLO | MIT | Yes | Public | Direct | EVALUATE |
| DS-112 | ismh16/PCBA-Dataset | GitHub | https://github.com/ismh16/PCBA-Dataset | Detection | UNKNOWN | UNKNOWN | NONE | No | Public | Manual | REJECT (license) |
| DS-113 | VanillaHours/pcbDefectDetectionYOLO | GitHub | https://github.com/VanillaHours/pcbDefectDetectionYOLO | Detection | UNKNOWN | YOLO | MIT | Yes | Public | Direct | EVALUATE |
| DS-114 | ajosegun/PCBQualityControl | GitHub | https://github.com/ajosegun/PCBQualityControl | Segmentation | UNKNOWN | UNKNOWN | NONE | No | Public | Manual | REJECT (license) |
| DS-115 | IACA-Electronique/PCB-oriented-object-detection-for-Hailo | GitHub | https://github.com/IACA-Electronique/PCB-oriented-object-detection-for-Hailo | OBB | UNKNOWN | YOLO-OBB | GPL-3.0 | Copyleft | Public | Direct | EVALUATE |
| DS-116 | ChungKein4320/pcb-defect-detection-benchmark | GitHub | https://github.com/ChungKein4320/pcb-defect-detection-benchmark | Benchmark | UNKNOWN | UNKNOWN | NONE | No | Public | Manual | REJECT (license) |

---

## 2. Nguồn cần đăng ký

| Nguồn | URL | Yêu cầu |
|---|---|---|
| Roboflow Universe | https://universe.roboflow.com | Tài khoản + API key |
| Kaggle | https://www.kaggle.com/datasets | Tài khoản + terms |
| FICS-PCB | https://www.trust-hub.org | Đăng ký học thuật |
| Mendeley Data | https://data.mendeley.com | Một số cần đăng ký |

---

## 3. Nguồn NOT_VERIFIED

| Nguồn | Lý do |
|---|---|
| DeepPCB (URL đoán) | 404 |
| PCB-DSLR (URL đoán) | 404 |
| HRIPCB (URL đoán) | 404 |
| PKU-Market-PCB (URL đoán) | 404 |
| FICS-PCB | Không truy cập được |
| Roboflow search | 403 (cần JS) |

---

## 4. Ghi chú quan trọng

1. **Số ảnh "UNKNOWN"** = README không nêu rõ, cần download để đếm.
2. **License "NONE"** = repo không có file license → không được dùng.
3. **License "NOASSERTION"** = GitHub không nhận diện được → cần đọc thủ công.
4. **RobotHuman/PCB_defect** là synthetic defect (Photoshop) — không phải defect thật.
5. **P-E-R-O/unified-pcb-components-24c** đã chống leakage bằng board-cluster isolation — phù hợp train/test nghiêm túc.
