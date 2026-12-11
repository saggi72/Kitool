# Dataset License Audit — M25.1

**Ngày:** 2026-12-11

---

## 1. Nguyên tắc

- License được đọc từ API metadata (GitHub license API, Hugging Face cardData).
- **Không suy đoán** quyền thương mại từ việc dataset public.
- License "NONE" = không có license → **không được dùng**.
- License "NOASSERTION" = GitHub không nhận diện → cần đọc thủ công.
- License "other" = có license riêng → cần đọc file LICENSE.

---

## 2. Bảng audit

| Dataset | License | Cho thương mại | Attribution | Share-alike | Ghi chú |
|---|---|---|---|---|---|
| P-E-R-O/unified-pcb-components-24c | CC-BY-4.0 | **Có** | Có | Không | Tốt nhất |
| LibreYOLO/printed-circuit-board | CC-BY-4.0 | **Có** | Có | Không | Roboflow 100 |
| RobotHuman/PCB_defect | MIT | **Có** | Có | Không | Synthetic defect |
| Tanishjain9/industrial-pcb-defect-detection-dataset | MIT | **Có** | Có | Không | Industrial |
| chinthysl/AXI_PCB_defect_detection | MIT | **Có** | Có | Không | 64 stars |
| VanillaHours/pcbDefectDetectionYOLO | MIT | **Có** | Có | Không | Defect YOLO |
| olegofriendz/yolov8-pcb-detection | MIT | **Có** | Có | Không | 1.5 GB |
| IACA-Electronique/PCB-oriented-object-detection-for-Hailo | GPL-3.0 | Có (copyleft) | Có | **Có** | Phải mở source nếu phân phối |
| tutitata/PCB_COMPONENTS_LABELLED | UNKNOWN | **Không rõ** | ? | ? | Cần hỏi tác giả |
| keremberke/pcb-defect-segmentation | UNKNOWN | **Không rõ** | ? | ? | Roboflow source |
| ParsaVictor/pcb-component-detection | other (research) | **Không** | ? | ? | Research only |
| ParsaVictor/pcb-solder-defect-detection | other | **Không** | ? | ? | Research only |
| wangshnegqi/pcb-component-detection-dataset-yolo | NOASSERTION | **Không rõ** | ? | ? | Cần đọc thủ công |
| ismh16/PCBA-Dataset | NONE | **Không** | - | - | Không có license |
| ajosegun/PCBQualityControl | NONE | **Không** | - | - | Không có license |
| ChungKein4320/pcb-defect-detection-benchmark | NONE | **Không** | - | - | Không có license |

---

## 3. Phân loại theo mức độ an toàn

### An toàn cho thương mại (dùng được ngay)

1. `P-E-R-O/unified-pcb-components-24c` — CC-BY-4.0
2. `LibreYOLO/printed-circuit-board` — CC-BY-4.0
3. `RobotHuman/PCB_defect` — MIT
4. `Tanishjain9/industrial-pcb-defect-detection-dataset` — MIT
5. `chinthysl/AXI_PCB_defect_detection` — MIT
6. `VanillaHours/pcbDefectDetectionYOLO` — MIT
7. `olegofriendz/yolov8-pcb-detection` — MIT

### Chỉ nghiên cứu (không thương mại)

1. `ParsaVictor/pcb-component-detection` — research-use-mixed-sources
2. `ParsaVictor/pcb-solder-defect-detection` — other

### Cần xác minh thêm

1. `tutitata/PCB_COMPONENTS_LABELLED` — UNKNOWN
2. `keremberke/pcb-defect-segmentation` — UNKNOWN
3. `wangshnegqi/pcb-component-detection-dataset-yolo` — NOASSERTION

### Không dùng được

1. `ismh16/PCBA-Dataset` — NONE
2. `ajosegun/PCBQualityControl` — NONE
3. `ChungKein4320/pcb-defect-detection-benchmark` — NONE

---

## 4. Nghĩa vụ khi dùng

### CC-BY-4.0

- Ghi attribution cho tác giả
- Ghi link tới license
- Ghi rõ nếu có sửa đổi
- Không áp dụng thêm hạn chế

### MIT

- Giữ copyright notice + license text trong bản phân phối
- Không bảo hành

### GPL-3.0

- Nếu phân phối sản phẩm dùng dataset → phải mở source theo GPL
- **Không phù hợp** cho Kitool thương mại

---

## 5. Khuyến nghị

1. **Dùng ngay:** `P-E-R-O/unified-pcb-components-24c` (CC-BY-4.0)
2. **Smoke test:** `LibreYOLO/printed-circuit-board` (CC-BY-4.0, nhỏ)
3. **Defect test:** `RobotHuman/PCB_defect` (MIT, synthetic)
4. **Tránh:** mọi dataset license NONE
5. **Xác minh trước khi dùng thương mại:** UNKNOWN, NOASSERTION, other
