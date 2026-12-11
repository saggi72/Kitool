# Dataset Ranking — M25.1

**Ngày:** 2026-12-11
**Phương pháp:** Chấm 0–5 theo 8 tiêu chí, mỗi mục đích xếp riêng.

---

## 1. Tiêu chí chấm

| Tiêu chí | Ý nghĩa |
|---|---|
| Relevance | Đúng task (detection/segmentation/defect) |
| Annotation quality | Chất lượng nhãn |
| Real-world quality | Ảnh thật vs synthetic |
| Class coverage | Số class component |
| Diversity | Đa dạng board/ánh sáng/góc |
| License | Phù hợp thương mại |
| Accessibility | Dễ tải, không cần đăng ký |
| Conversion effort | Dễ chuyển sang Kitool format |

**UNKNOWN** = không chấm, ghi UNKNOWN (không bịa điểm).

---

## 2. Ranking — Component Detection

| Hạng | Dataset | Rel | Ann | Real | Class | Div | Lic | Acc | Conv | Tổng |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | P-E-R-O/unified-pcb-components-24c | 5 | 5 | 4 | 5 | 4 | 5 | 5 | 5 | **38** |
| 2 | tutitata/PCB_COMPONENTS_LABELLED | 5 | 4 | 4 | 4 | 3 | UNKNOWN | 5 | 5 | 30+ |
| 3 | ParsaVictor/pcb-component-detection | 5 | 4 | 4 | 4 | 3 | 2 | 5 | 5 | 32 |
| 4 | wangshnegqi/pcb-component-detection-dataset-yolo | 4 | 3 | 4 | 3 | 3 | UNKNOWN | 5 | 5 | 27+ |
| 5 | olegofriendz/yolov8-pcb-detection | 4 | 3 | 4 | 3 | 3 | 5 | 4 | 5 | 31 |

**Đề xuất:** `P-E-R-O/unified-pcb-components-24c` — điểm cao nhất, license rõ, split chống leakage.

---

## 3. Ranking — Component Segmentation

| Hạng | Dataset | Rel | Ann | Real | Class | Div | Lic | Acc | Conv | Tổng |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | keremberke/pcb-defect-segmentation | 4 | 4 | 4 | 4 | 2 | UNKNOWN | 5 | 4 | 27+ |
| 2 | ajosegun/PCBQualityControl | 3 | UNKNOWN | 4 | UNKNOWN | 3 | 1 | 5 | UNKNOWN | 16+ |

**Đề xuất:** `keremberke/pcb-defect-segmentation` — có mask thật, nhưng nhỏ (189 ảnh) và license UNKNOWN.

---

## 4. Ranking — Defect Inspection

| Hạng | Dataset | Rel | Ann | Real | Class | Div | Lic | Acc | Conv | Tổng |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Tanishjain9/industrial-pcb-defect-detection-dataset | 5 | 4 | 4 | 4 | 4 | 5 | 5 | 5 | **36** |
| 2 | chinthysl/AXI_PCB_defect_detection | 4 | 4 | 4 | 4 | 3 | 5 | 5 | 5 | 34 |
| 3 | VanillaHours/pcbDefectDetectionYOLO | 4 | 3 | 4 | 3 | 3 | 5 | 5 | 5 | 32 |
| 4 | RobotHuman/PCB_defect | 4 | 4 | 2 | 4 | 3 | 5 | 5 | 4 | 31 |
| 5 | ParsaVictor/pcb-solder-defect-detection | 4 | 4 | 4 | 4 | 3 | 2 | 5 | 5 | 31 |

**Đề xuất:** `Tanishjain9/industrial-pcb-defect-detection-dataset` — MIT, industrial thật.
**Lưu ý:** `RobotHuman/PCB_defect` là synthetic defect (Photoshop) → real-world score thấp.

---

## 5. Ranking — Real-world Domain Adaptation

| Hạng | Dataset | Lý do |
|---|---|---|
| 1 | P-E-R-O/unified-pcb-components-24c | 6794 ảnh, đa dạng board |
| 2 | ParsaVictor/pcb-component-detection | High-resolution, nhiều nguồn |
| 3 | tutitata/PCB_COMPONENTS_LABELLED | 17 class, tiled |
| 4 | LibreYOLO/printed-circuit-board | Roboflow 100, đa dạng |

**Khoảng trống:** Không có dataset ảnh chụp PCB assembled với đa dạng góc/ánh sáng/điện thoại.

---

## 6. Ranking — Placement Analysis

**Không có dataset công khai** cho placement analysis (component grouping, functional region).

Kitool phải tự sinh từ KiCad (Plan B7 — synthetic dataset generation).

---

## 7. Tổng kết

| Mục đích | Nguồn tốt nhất | License |
|---|---|---|
| Component detection | P-E-R-O/unified-pcb-components-24c | CC-BY-4.0 |
| Component segmentation | keremberke/pcb-defect-segmentation | UNKNOWN |
| Defect inspection | Tanishjain9/industrial-pcb-defect-detection-dataset | MIT |
| Real-world adaptation | P-E-R-O/unified-pcb-components-24c | CC-BY-4.0 |
| Placement analysis | (tự sinh từ KiCad) | — |
