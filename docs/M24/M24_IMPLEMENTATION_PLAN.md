# M24 Implementation Plan — Vision-Guided PCB Inspection Engine

**Ngày:** 2026-12-09  
**Trạng thái:** Kế hoạch (chờ phê duyệt)

---

## 1. Tổng quan

M24 bổ sung khả năng kiểm tra PCB bằng hình ảnh, kết hợp Computer Vision với PCB data từ KiCad.

**Nguyên tắc:** Computer Vision quan sát; PCB Intelligence diễn giải; KiCad geometry và DRC vẫn là authoritative.

---

## 2. Phạm vi

### Trong phạm vi M24

| Phase | Nội dung |
|---|---|
| 1 | Image processing foundation |
| 2 | PCB feature detection |
| 3 | Image-to-PCB registration |
| 4 | Component recognition |
| 5 | Functional region analysis |
| 6 | Visual PASS/FAIL inspection |
| 7 | Reference layout comparison |
| 8 | Inspection reporting |
| 9 | GUI integration |
| 10 | Validation & benchmark |

### Ngoài phạm vi (defer M25/M26)

- Automatic component repositioning
- Automatic rotation correction
- Closed-loop placement optimization
- AI-driven placement control

---

## 3. Dependencies

### Cần cài

| Package | Mục đích | Size |
|---|---|---|
| `opencv-python-headless` | Image processing | ~60 MB |
| `numpy` | Numerical processing | ~15 MB |

### Đã có

| Package | Mục đích |
|---|---|
| PyQt6 | GUI |
| PyYAML | Config |
| sexpdata | S-expression parsing |
| pypdf | PDF extraction |

### Không cần

| Package | Lý do |
|---|---|
| Pillow | OpenCV đủ |
| SciPy | NumPy đủ |
| Shapely | Geometry module M23 đủ |
| PyTorch/YOLO | Không dùng deep learning |

---

## 4. Phase 1 — Image Processing Foundation

### 4.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 1.1 | `vision/image_io.py` | Load PNG/JPG/BMP, metadata, validation |
| 1.2 | `vision/image_io.py` | Normalize: grayscale, resize, threshold |
| 1.3 | `vision/models.py` | `ImageMetadata`, `ImageProcessingResult` |
| 1.4 | `tests/test_m24_image_io.py` | 15+ tests |
| 1.5 | `pyproject.toml` | Optional dependency `vision` |

### 4.2 Acceptance criteria

- [ ] Load PNG, JPG, BMP
- [ ] Reject invalid/corrupted files với error rõ ràng
- [ ] Extract metadata: width, height, channels, format, hash
- [ ] Normalize: grayscale, resize, threshold
- [ ] Không modify original image
- [ ] Deterministic preprocessing
- [ ] 15+ tests pass

---

## 5. Phase 2 — PCB Feature Detection

### 5.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 2.1 | `vision/feature_detection.py` | Board boundary detection |
| 2.2 | `vision/feature_detection.py` | Component region detection |
| 2.3 | `vision/models.py` | `PCBFeature`, `BoardBoundary` |
| 2.4 | `vision/feature_detection.py` | Annotated image generation |
| 2.5 | `tests/test_m24_feature_detection.py` | 12+ tests |

### 5.2 Acceptance criteria

- [ ] Detect board boundary từ render
- [ ] Detect component regions (contour-based)
- [ ] Mỗi detection có confidence + provenance
- [ ] Annotated image với bounding boxes
- [ ] 12+ tests pass

---

## 6. Phase 3 — Image-to-PCB Registration

### 6.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 3.1 | `vision/registration.py` | Coordinate systems definition |
| 3.2 | `vision/registration.py` | Affine transform từ board bbox |
| 3.3 | `vision/models.py` | `CoordinateTransform`, `RegistrationResult` |
| 3.4 | `vision/registration.py` | Validation: error, confidence |
| 3.5 | `tests/test_m24_registration.py` | 10+ tests |

### 6.2 Acceptance criteria

- [ ] Map image coords → PCB coords
- [ ] Scale + translation + rotation
- [ ] Registration error measurement
- [ ] Refuse association khi confidence thấp
- [ ] 10+ tests pass

---

## 7. Phase 4 — Component Recognition

### 7.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 4.1 | `vision/component_match.py` | Candidate generation |
| 4.2 | `vision/component_match.py` | Matching pipeline |
| 4.3 | `vision/models.py` | `ComponentDetection`, `ComponentMatch` |
| 4.4 | `vision/component_match.py` | Status: MATCHED, AMBIGUOUS, UNMATCHED |
| 4.5 | `tests/test_m24_component_match.py` | 12+ tests |

### 7.2 Acceptance criteria

- [ ] Match detection → footprint
- [ ] Evidence: position, bbox, rotation
- [ ] Status rõ ràng
- [ ] Không force match khi thiếu evidence
- [ ] 12+ tests pass

---

## 8. Phase 5 — Functional Region Analysis

### 8.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 5.1 | `vision/region_analysis.py` | Reuse `BlockAssignment` |
| 5.2 | `vision/region_analysis.py` | Region generation từ blocks |
| 5.3 | `vision/region_analysis.py` | Compactness, fragmentation metrics |
| 5.4 | `vision/models.py` | `FunctionalRegion` |
| 5.5 | `tests/test_m24_region_analysis.py` | 10+ tests |

### 8.2 Acceptance criteria

- [ ] Region từ functional blocks
- [ ] Metrics: compactness, fragmentation, separation
- [ ] Violation detection
- [ ] 10+ tests pass

---

## 9. Phase 6 — Visual Inspection

### 9.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 6.1 | `vision/inspection.py` | Inspection rules |
| 6.2 | `vision/inspection.py` | Visual placement checks |
| 6.3 | `vision/inspection.py` | Geometric placement checks |
| 6.4 | `vision/models.py` | `VisualInspectionFinding` |
| 6.5 | `tests/test_m24_inspection.py` | 15+ tests |

### 9.2 Acceptance criteria

- [ ] Visual placement rules
- [ ] Geometric placement rules
- [ ] Status: PASS, FAIL, WARNING, NOT_VERIFIED
- [ ] Mỗi FAIL có evidence đầy đủ
- [ ] 15+ tests pass

---

## 10. Phase 7 — Reference Comparison

### 10.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 7.1 | `vision/reference_compare.py` | Reference management |
| 7.2 | `vision/reference_compare.py` | Comparison metrics |
| 7.3 | `vision/models.py` | `ReferenceLayout`, `LayoutComparisonResult` |
| 7.4 | `vision/reference_compare.py` | Comparison report |
| 7.5 | `tests/test_m24_reference_compare.py` | 8+ tests |

### 10.2 Acceptance criteria

- [ ] Compare current vs reference
- [ ] Metrics: outline, distribution, deviation
- [ ] Không require pixel similarity
- [ ] 8+ tests pass

---

## 11. Phase 8 — Reporting

### 11.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 8.1 | `vision/report.py` | JSON report |
| 8.2 | `vision/report.py` | Markdown report |
| 8.3 | `vision/report.py` | HTML report |
| 8.4 | `vision/report.py` | Annotated PNG output |
| 8.5 | `tests/test_m24_report.py` | 6+ tests |

### 11.2 Acceptance criteria

- [ ] JSON, Markdown, HTML
- [ ] Annotated images
- [ ] Tích hợp với reporting hiện có
- [ ] 6+ tests pass

---

## 12. Phase 9 — GUI Integration

### 12.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 9.1 | `gui/panels/vision_inspector.py` | Image viewer |
| 9.2 | `gui/panels/vision_inspector.py` | Inspection overlay |
| 9.3 | `gui/panels/vision_inspector.py` | Failure navigation |
| 9.4 | `gui/main_window.py` | Register panel |
| 9.5 | `tests/test_m24_gui.py` | 8+ tests |

### 12.2 Acceptance criteria

- [ ] Load, zoom, pan image
- [ ] Overlay: boundary, detections, regions, markers
- [ ] Click failure → highlight component
- [ ] Worker thread cho processing
- [ ] 8+ tests pass

---

## 13. Phase 10 — Validation & Benchmark

### 13.1 Tasks

| Task | File | Mô tả |
|---|---|---|
| 10.1 | Full regression | 1062+ tests |
| 10.2 | Benchmark | 3 demo boards + KiCad demos |
| 10.3 | `docs/M24/M24_BENCHMARK_REPORT.md` | Metrics |
| 10.4 | `docs/M24/M24_COMPLETION_REPORT.md` | Tổng kết |

### 13.2 Acceptance criteria

- [ ] Full regression pass
- [ ] Benchmark trên board thật
- [ ] Metrics: precision, recall, runtime
- [ ] Completion report

---

## 14. Tổng số tests dự kiến

| Phase | Tests |
|---|---|
| 1 | 15 |
| 2 | 12 |
| 3 | 10 |
| 4 | 12 |
| 5 | 10 |
| 6 | 15 |
| 7 | 8 |
| 8 | 6 |
| 9 | 8 |
| **Tổng** | **96** |

**Full suite sau M24:** 1062 + 96 = **1158 tests**

---

## 15. Rủi ro và giảm thiểu

| Rủi ro | Mức độ | Giảm thiểu |
|---|---|---|
| OpenCV không cài được | Trung bình | Fallback: skip M24 |
| Registration không chính xác | Cao | Chỉ dùng KiCad render |
| Component detection false positive | Cao | Confidence threshold |
| GUI performance | Trung bình | Worker thread |
| Test images không đủ | Trung bình | Generate thêm từ demo boards |

---

## 16. Câu hỏi cần xác nhận

1. **Cài OpenCV + NumPy** vào venv? (optional dependency)
2. **Chỉ hỗ trợ KiCad render PNG** trong M24? (không photograph)
3. **Registration:** affine transform từ board bbox — OK?
4. **Component detection:** contour-based — OK?
5. **GUI:** thêm panel mới `vision_inspector.py` — OK?

---

**Trạng thái:** Chờ phê duyệt trước PHASE 1.
