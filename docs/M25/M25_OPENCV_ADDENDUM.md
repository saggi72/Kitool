# M25 Addendum — OpenCV PCB Vision & Placement Analysis

**Ngày:** 2026-12-11
**Trạng thái:** Hoàn thành

---

## 1. Tổng quan

Tích hợp OpenCV làm lớp xử lý thị giác máy tính trong M25. OpenCV không
chỉ load ảnh mà tham gia toàn bộ pipeline phân tích layout.

**Nguyên tắc:** OpenCV quan sát chất lượng layout trực quan; KiCad cung
cấp hình học PCB authoritative; Placement Feedback chuyển findings đã
xác minh thành đề xuất tối ưu an toàn.

---

## 2. Kiến trúc

Package mới: `src/phase1/vision/opencv_engine/`

| Module | Nội dung |
|---|---|
| `preprocessing.py` | Load, color space, denoise, contrast, threshold |
| `detection.py` | Board boundary (Canny + contour), component regions |
| `registration.py` | Board box affine, homography với residual check |
| `layout_analysis.py` | Group metrics, density heatmap, nearest-neighbor |
| `anomaly.py` | Reference comparison, visual anomaly detection |

Module M25 mới: `src/phase1/pcb/placement_feedback/visual_eval.py`

- Render proxy layout (courtyard top-down)
- Evaluate visual metrics qua OpenCV engine
- Visual objective cho optimizer

---

## 3. Pipeline

```
Ảnh PCB
   ↓
Load (imdecode, hỗ trợ non-ASCII path)
   ↓
Preprocess (gray/HSV/LAB, denoise, contrast, threshold)
   ↓
Board boundary (Canny + morphological close + largest contour)
   ↓
Component regions (crop board → Otsu → contours)
   ↓
Registration (board box affine / homography + residual)
   ↓
Layout analysis (group metrics, density heatmap)
   ↓
Anomaly detection (fragmentation, density, reference deviation)
   ↓
Visual objective → M25 optimizer
```

---

## 4. Kết quả đo trên render thật

**power_module-matched.png (1568×872):**

| Metric | Giá trị |
|---|---|
| Board detection | SUGGESTED, confidence 0.85 |
| Board size | 666×332 px (sau resize 800px) |
| Component regions | **12** (khớp 12 footprints) |
| Registration | SUGGESTED, confidence 0.85 |
| Group compactness | 0.73 |
| Density hotspots | 12 |
| Anomalies | 1 (HIGH_LOCAL_DENSITY) |

---

## 5. Tích hợp M25

### Visual objective

`visual_eval.py` render layout proxy → OpenCV analyze → visual cost:

```
visual_cost = mean_density × 4 + 0.1 × anomaly_count − 0.3 × compactness
```

- `mean_density` đo mức độ chiếm board (peak density luôn = 1.0 sau
  normalize nên không dùng được để rank)
- Candidate di chuyển component gần nhóm → cost giảm

### Controller

`ControllerConfig.use_visual_analysis = True` (mặc định):

- Phân tích tối đa `max_visual_candidates = 20` candidate
- Visual cost đưa vào ranking qua `visual_costs` param
- Không verified → objective bị loại, không gán điểm tùy tiện

---

## 6. Tests

| File | Nội dung | Số test |
|---|---|---|
| `test_m25_opencv.py` | Preprocessing, detection, registration, layout, anomaly | 68 |
| `test_m25_visual_eval.py` | Render, evaluate, compare, objective | 15 |
| **Tổng mới** | | **83** |

**Full suite:** 1454 passed, pyflakes 0.

---

## 7. Hạn chế

| Hạn chế | Status |
|---|---|
| Component detection trên ảnh chụp thật | NOT_VERIFIED (cần perspective correction) |
| OCR đọc reference text | NOT_IMPLEMENTED (optional) |
| Pad detection chi tiết | PARTIALLY_COMPLETE (contour chung) |
| Structural similarity (SSIM) | NOT_IMPLEMENTED (dùng edge + occupancy) |
| GPU acceleration | Không cần (CPU-only) |

---

## 8. Acceptance criteria

| Tiêu chí | Status |
|---|---|
| OpenCV load và xử lý ảnh PCB thật | COMPLETE |
| Board boundary detect hoặc NOT_VERIFIED | COMPLETE |
| Component regions extract | COMPLETE (12/12 trên power_module) |
| Image → PCB coordinates khi registration tin cậy | COMPLETE |
| Visual inspection findings | COMPLETE |
| Functional grouping analysis | COMPLETE |
| Density heatmap | COMPLETE |
| Reference comparison | COMPLETE |
| Candidate evaluation với OpenCV metrics | COMPLETE |
| Evidence images | COMPLETE (`draw_detections`, overlay) |
| Automated tests | COMPLETE (83 tests) |
| CPU-only | COMPLETE |
