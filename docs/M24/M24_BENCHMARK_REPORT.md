# M24 Benchmark Report — Vision-Guided PCB Inspection Engine

**Ngày:** 2026-12-09
**Trạng thái:** Hoàn thành Phase 10

---

## 1. Mục tiêu

Đo hiệu năng và chất lượng pipeline M24 trên 3 demo board thật:
`power_module`, `control_module`, `signal_module`.

Pipeline đo:

1. Load ảnh (QImage → NumPy)
2. Feature detection (board boundary + component regions)
3. Registration (board box → PCB mm)
4. Component matching (detection → footprint KiCad)
5. Inspection (PASS/FAIL/WARNING/NOT_VERIFIED)

---

## 2. Kết quả

| Board | Image | Board (px) | Board (mm) | Detections | Footprints | Registration | Matched | Ambiguous | Unmatched | Inspection | Total (ms) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| power_module | 1568×872 | 1302×650 | 106.0×52.9 | 82 | 12 | SUGGESTED | 6 | 39 | 33 | FAIL | 1063 |
| control_module | 1568×872 | 1302×396 | 106.0×32.3 | 68 | 10 | SUGGESTED | 5 | 41 | 17 | FAIL | 678 |
| signal_module | 1568×872 | 1303×452 | 110.0×38.2 | 54 | 10 | SUGGESTED | 7 | 36 | 8 | FAIL | 761 |

**Trung bình:** 834 ms/board, 68 detections/board.

---

## 3. Phân tích

### 3.1 Registration — đạt

Board boundary trong ảnh khớp aspect ratio với board KiCad:

- power_module: 1302/650 = 2.00 vs 106.0/52.9 = 2.00
- control_module: 1302/396 = 3.29 vs 106.0/32.3 = 3.28
- signal_module: 1303/452 = 2.88 vs 110.0/38.2 = 2.88

Scale và offset được tính chính xác; registration SUGGESTED trên cả 3 board.

### 3.2 Detection — nhiều false positive

Số detection (54–82) lớn hơn nhiều so với số footprint (10–12). Nguyên nhân:

- Silkscreen text và logo tạo region sáng
- Pad copper tạo region riêng
- Vùng copper pour tạo region lớn

Đây là hạn chế đã biết của phương pháp threshold + connected components
không có OpenCV. Detection không phân biệt được component với silkscreen.

### 3.3 Matching — không force match

Kết quả matching phản ánh trung thực chất lượng detection:

- Matched: 5–7 component được xác nhận rõ ràng
- Ambiguous: nhiều detection gần nhau (silkscreen cạnh component)
- Unmatched: detection không khớp footprint nào

Engine **không force match** khi evidence yếu — đúng nguyên tắc thiết kế.

### 3.4 Inspection — FAIL trung thực

Inspection báo FAIL vì có unmatched/ambiguous. Đây là hành vi đúng:
ảnh render chưa được lọc silkscreen nên chưa thể PASS toàn bộ.

---

## 4. Hạn chế

| Hạn chế | Ảnh hưởng | Hướng cải thiện |
|---|---|---|
| Không có OpenCV | Threshold đơn giản, nhiều false positive | Cài OpenCV khi môi trường cho phép |
| Không lọc silkscreen | Detection lẫn text/logo | Lọc theo màu silkscreen (trắng) |
| Không có perspective correction | Photograph NOT_VERIFIED | Homography từ 4 anchor |
| Footprint size từ courtyard | Size check bị skip nếu thiếu | Đọc courtyard từ KiCad |

---

## 5. Kết luận

Pipeline M24 hoạt động end-to-end trên renders thật:

- ✅ Load ảnh, detect boundary, registration chính xác
- ✅ Matching không force, status rõ ràng
- ✅ Inspection trung thực, không che giấu NOT_VERIFIED
- ⚠️ Detection cần lọc silkscreen để giảm false positive
- ⚠️ Photograph cần perspective correction (defer M25)

**Nguyên tắc giữ vững:** Computer Vision quan sát; PCB Intelligence diễn
giải; KiCad geometry vẫn là authoritative.
