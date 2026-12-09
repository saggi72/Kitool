# M24 Architecture Audit — Vision-Guided PCB Inspection Engine

**Ngày audit:** 2026-12-09  
**Milestone:** M24  
**Trạng thái:** PHASE 0 hoàn thành (chỉ phân tích, chưa sửa code)

---

## 1. Repository Status

| Hạng mục | Trạng thái |
|---|---|
| Branch | `main` |
| Working tree | **Sạch** |
| Local vs remote | **Ahead 6 commits** (M21, M22, M23, báo cáo) |
| Commit gần nhất | `86705fc` (local) |
| Pyflakes | 0 warnings |
| Tests collected | **1062** |
| Python | 3.12.3 |
| KiCad | 10.0.7 |

**Dependencies hiện có:** PyYAML, sexpdata, PyQt6, pytest, pytest-qt, pypdf  
**KHÔNG có:** OpenCV, NumPy, Pillow, SciPy, Shapely

---

## 2. Existing Architecture Summary

### 2.1 Package structure

```
src/phase1/
├── ai/               AI providers (Ollama, LM Studio, OpenAI-compat, file)
├── blocks/           M05 Functional Block + M22.1 User Override
├── circuit/          M03 Circuit topology analysis
├── config/           YAML config (block, validation, net class, AI)
├── gui/              M11 PyQt6 desktop app (22 panels + services + workers)
├── kicad_flow/       M16 ERC, BOM, flow
├── knowledge/        M09 Knowledge base + M22.3 Datasheet Current
├── model/            Unified model, consistency
├── orchestration/    M08 Pipeline staged runner
├── pcb/              M12–M15, M18, M21, M22.2, M23
│   ├── autorouting/  M15 A* router + M23 via stitching + diff pair
│   ├── autolayout/   M14 auto-layout
│   └── review/       M13 PCB review + M21 track sizing
├── pin_logic/        M02 Pin Logic
├── reporting/        M07 output generation
├── review/           M10 design review
├── understanding/    M09 circuit understanding
└── validation/       M07 validation
```

### 2.2 Entry points

| Entry point | File |
|---|---|
| CLI | `src/phase1/cli.py` — 20 commands |
| Pipeline | `src/phase1/orchestration/runner.py` — `run_pipeline()` |
| PCB Review | `src/phase1/pcb/review/engine.py` — `run_pcb_review()` |
| GUI | `src/phase1/gui/app.py` — `run()` |

---

## 3. Historical Milestone Verification

| Milestone | Capability | Status | Evidence |
|---|---|---|---|
| M01 | KiCad netlist parser | **IMPLEMENTED** | `kicad.py`, 870+ tests |
| M02 | Pin Logic | **IMPLEMENTED** | `pin_logic/` |
| M03 | Circuit topology | **IMPLEMENTED** | `circuit/` |
| M04 | Connectivity graph | **IMPLEMENTED** | `graph.py` |
| M05 | Functional blocks | **IMPLEMENTED** | `blocks/classifier.py` |
| M06 | Local AI | **IMPLEMENTED** | `ai/` |
| M07 | Validation | **IMPLEMENTED** | `validation/` |
| M08 | Pipeline | **IMPLEMENTED** | `orchestration/` |
| M09 | Understanding | **IMPLEMENTED** | `understanding/`, `knowledge/` |
| M10 | Design review | **IMPLEMENTED** | `review/` |
| M11 | GUI | **IMPLEMENTED** | `gui/` — 22 panels |
| M12 | PCB layout prep | **IMPLEMENTED** | `pcb/board.py`, `component_model.py` |
| M13 | PCB review | **IMPLEMENTED** | `pcb/review/` — 8 modules + DRC |
| M14 | Auto-layout | **IMPLEMENTED** | `pcb/autolayout/` |
| M15 | Auto-routing | **IMPLEMENTED** | `pcb/autorouting/` — A* |
| M16 | ERC/BOM/flow | **IMPLEMENTED** | `kicad_flow/` |
| M17 | Demo circuits | **IMPLEMENTED** | `tests/demo_circuits/` |
| M18 | Track sizing | **IMPLEMENTED** | `pcb/track_sizing.py` |
| M19 | Reference boards | **IMPLEMENTED** | `tests/demo_circuits/analyze_reference_boards.py` |
| M20 | External schematics | **IMPLEMENTED** | `tests/test_m20_external_schematics.py` |
| M21 | Track sizing in M13 | **IMPLEMENTED** | `pcb/review/track_sizing_review.py` |
| M22.1 | User override | **IMPLEMENTED** | `blocks/override.py` |
| M22.2 | Net class engine | **IMPLEMENTED** | `pcb/net_class.py` |
| M22.3 | Datasheet current | **IMPLEMENTED** | `knowledge/current.py` |
| M23.1 | Via stitching | **IMPLEMENTED** | `pcb/autorouting/via_stitching.py` |
| M23.2 | Differential pair | **IMPLEMENTED** | `pcb/autorouting/diff_pair.py` |

**Kết luận:** M01–M23 đã IMPLEMENTED với test evidence.

---

## 4. Reusable Modules cho M24

### 4.1 PCB geometry và component models

| Module | Tái sử dụng cho |
|---|---|
| `pcb/review/data_analyzer.py` | `PCBAnalysisModel` — footprints, tracks, vias, zones, board |
| `pcb/component_model.py` | `FootprintModel`, `PadModel` với provenance |
| `pcb/board.py` | `BoardGeometry` — outline, keepouts, connectors |
| `pcb/autorouting/geometry.py` | Point-in-polygon, polygon helpers (M23) |

### 4.2 Functional blocks

| Module | Tái sử dụng cho |
|---|---|
| `blocks/classifier.py` | `BlockAssignment` — component → block |
| `blocks/hierarchy.py` | `BlockRecord` — components, nets, dependencies |
| `blocks/override.py` | User override (M22.1) |

### 4.3 Review và findings

| Module | Tái sử dụng cho |
|---|---|
| `pcb/review/findings.py` | `PCBFinding`, `PCBFindingCollector` — status model |
| `pcb/review/engine.py` | `run_pcb_review()` — module orchestration |
| `pcb/review/report.py` | Report generation pattern |

### 4.4 GUI

| Module | Tái sử dụng cho |
|---|---|
| `gui/panels/schematic_viewer.py` | SVG viewer pattern (zoom/pan) |
| `gui/workers/worker.py` | Background worker (QThread) |
| `gui/services/analysis.py` | Analysis service pattern |
| `gui/main_window.py` | Panel registration |

### 4.5 Rendering

| Nguồn | Tái sử dụng cho |
|---|---|
| `kicad-cli pcb render` | Tạo PNG từ PCB (dùng trong M17) |
| `output/renders/*.png` | Test images có sẵn |
| `demo_projects/*/routed_board.png` | Test images có sẵn |

---

## 5. Missing Capabilities

| Capability | Trạng thái | Ghi chú |
|---|---|---|
| Image loading | **NOT_IMPLEMENTED** | Không có Pillow/OpenCV |
| Image processing | **NOT_IMPLEMENTED** | Không có OpenCV/NumPy |
| Feature detection | **NOT_IMPLEMENTED** | — |
| Image-to-PCB registration | **NOT_IMPLEMENTED** | — |
| Component recognition | **NOT_IMPLEMENTED** | — |
| Visual inspection | **NOT_IMPLEMENTED** | — |
| Reference comparison | **NOT_IMPLEMENTED** | — |
| Image viewer GUI | **NOT_IMPLEMENTED** | Chỉ có SVG viewer |
| PCB render integration | **PARTIALLY** | CLI render có, chưa có Python wrapper |

---

## 6. Technical Feasibility

### 6.1 OpenCV integration

| Hạng mục | Đánh giá |
|---|---|
| Package size | ~60 MB (opencv-python-headless) |
| Python 3.12 | ✅ Hỗ trợ |
| License | Apache 2.0 ✅ |
| Cần thiết | Có — feature detection, contour, threshold |

**Đề xuất:** `opencv-python-headless` (không cần GUI, nhỏ hơn).

### 6.2 NumPy

| Hạng mục | Đánh giá |
|---|---|
| Package size | ~15 MB |
| Cần thiết | Có — OpenCV dependency |

### 6.3 Image-to-PCB registration

**Thách thức chính:**
- KiCad render là orthographic → affine transform đủ
- Photograph cần perspective correction
- Cần anchor points (board outline, fiducials, known footprints)

**Giải pháp:**
- KiCad render: dùng board bbox từ PCB data + image bbox → scale + translate
- Photograph: cần user-provided anchors hoặc fiducial detection

### 6.4 Component detection

**Thách thức:**
- Component body vs silkscreen vs copper
- Rotation detection
- Dense layouts

**Giải pháp ban đầu:**
- Contour detection trên thresholded image
- Match với footprint bbox từ PCB data
- Không dùng deep learning (theo yêu cầu)

### 6.5 Rủi ro

| Rủi ro | Mức độ | Giảm thiểu |
|---|---|---|
| OpenCV không cài được | Trung bình | Fallback: Pillow cho basic, hoặc skip M24 |
| Registration không chính xác | **Cao** | Chỉ dùng KiCad render (orthographic), không photograph |
| Component detection false positive | Cao | Confidence threshold + user review |
| GUI performance | Trung bình | Worker thread, image downscale |
| Test images không đủ | Trung bình | Dùng output/renders có sẵn + generate thêm |

---

## 7. Proposed M24 Architecture

### 7.1 Module structure

```
src/phase1/vision/
├── __init__.py
├── image_io.py           # Image loading, metadata, normalization
├── models.py             # ImageMetadata, PCBFeature, ComponentDetection, ...
├── feature_detection.py  # Board boundary, component regions
├── registration.py       # Image-to-PCB coordinate transform
├── component_match.py    # Detection → footprint matching
├── region_analysis.py    # Functional region analysis (reuse blocks)
├── inspection.py         # Visual PASS/FAIL rules
├── reference_compare.py  # Reference layout comparison
└── report.py             # Inspection report generation
```

### 7.2 GUI integration

```
src/phase1/gui/panels/
└── vision_inspector.py   # PCB image viewer + inspection overlay
```

### 7.3 Data flow

```
PCB file + Render image
  → image_io.load() → ImageMetadata
  → feature_detection.detect() → PCBFeature[]
  → registration.register() → CoordinateTransform
  → component_match.match() → ComponentMatch[]
  → region_analysis.analyze() → FunctionalRegion[]
  → inspection.inspect() → VisualInspectionFinding[]
  → reference_compare.compare() → LayoutComparisonResult
  → report.write() → InspectionReport
```

### 7.4 Source authority

| Information | Authoritative source |
|---|---|
| Component reference | KiCad PCB (`PCBAnalysisModel`) |
| Footprint geometry | KiCad footprint (`FootprintModel`) |
| PCB coordinates | KiCad PCB |
| Electrical connectivity | KiCad netlist |
| DRC status | KiCad DRC |
| Visual appearance | Image processing |
| Detection confidence | Computer vision |
| Functional block | `blocks/classifier.py` |
| Placement constraints | `pcb/autolayout/constraints.py` |

**Computer Vision không bao giờ override KiCad data.**

---

## 8. Phase Implementation Plan

### Phase 1 — Image Processing Foundation

**Files:**
- `src/phase1/vision/__init__.py` (mới)
- `src/phase1/vision/image_io.py` (mới)
- `src/phase1/vision/models.py` (mới)
- `tests/test_m24_image_io.py` (mới)

**Dependencies:** `opencv-python-headless`, `numpy`

**Tests:** 15+ (format, invalid, corrupted, grayscale, transparent, rotation, reproducibility)

### Phase 2 — PCB Feature Detection

**Files:**
- `src/phase1/vision/feature_detection.py` (mới)
- `tests/test_m24_feature_detection.py` (mới)

**Tests:** 12+ (board boundary, component regions, synthetic, real render)

### Phase 3 — Image-to-PCB Registration

**Files:**
- `src/phase1/vision/registration.py` (mới)
- `tests/test_m24_registration.py` (mới)

**Tests:** 10+ (scale, rotation, translation, failure)

### Phase 4 — Component Recognition

**Files:**
- `src/phase1/vision/component_match.py` (mới)
- `tests/test_m24_component_match.py` (mới)

**Tests:** 12+ (identical, rotated, dense, ambiguous, unmatched)

### Phase 5 — Functional Region Analysis

**Files:**
- `src/phase1/vision/region_analysis.py` (mới)
- `tests/test_m24_region_analysis.py` (mới)

**Tests:** 10+ (compactness, fragmentation, violation)

### Phase 6 — Visual Inspection

**Files:**
- `src/phase1/vision/inspection.py` (mới)
- `tests/test_m24_inspection.py` (mới)

**Tests:** 15+ (placement, grouping, orientation, reference)

### Phase 7 — Reference Comparison

**Files:**
- `src/phase1/vision/reference_compare.py` (mới)
- `tests/test_m24_reference_compare.py` (mới)

**Tests:** 8+ (outline, distribution, deviation)

### Phase 8 — Reporting

**Files:**
- `src/phase1/vision/report.py` (mới)
- `tests/test_m24_report.py` (mới)

**Tests:** 6+ (JSON, Markdown, HTML)

### Phase 9 — GUI Integration

**Files:**
- `src/phase1/gui/panels/vision_inspector.py` (mới)
- `src/phase1/gui/main_window.py` (sửa)
- `tests/test_m24_gui.py` (mới)

**Tests:** 8+ (viewer, overlay, navigation)

### Phase 10 — Validation & Benchmark

**Files:**
- `docs/M24/M24_BENCHMARK_REPORT.md` (mới)
- `docs/M24/M24_COMPLETION_REPORT.md` (mới)

**Tests:** Full regression + benchmark

---

## 9. Exact Files Expected to Change in Phase 1

| File | Loại | Nội dung |
|---|---|---|
| `src/phase1/vision/__init__.py` | Mới | Package exports |
| `src/phase1/vision/image_io.py` | Mới | Load, metadata, normalize |
| `src/phase1/vision/models.py` | Mới | ImageMetadata, ImageProcessingResult |
| `tests/test_m24_image_io.py` | Mới | 15+ tests |
| `pyproject.toml` | Sửa | Thêm `vision` optional dependency |
| `docs/M24/M24_IMAGE_PROCESSING.md` | Mới | Image processing docs |

**Không sửa:** bất kỳ module hiện có nào trong Phase 1.

---

## 10. Audit Conclusion

### 10.1 Điểm mạnh

- **M01–M23 hoàn chỉnh** với 1062 tests
- **PCB geometry models** đầy đủ (`PCBAnalysisModel`, `FootprintModel`, `BoardGeometry`)
- **Functional blocks** có sẵn (`BlockAssignment`, `BlockRecord`)
- **Finding model** chuẩn (`PCBFinding` với status/severity/evidence)
- **GUI framework** hoàn chỉnh (22 panels, worker threads)
- **Test images** có sẵn (`output/renders/*.png`)
- **KiCad render** qua CLI hoạt động

### 10.2 Thách thức

- **Không có OpenCV/NumPy** — cần cài
- **Registration** là thách thức chính — chỉ nên dùng KiCad render (orthographic)
- **Component detection** cần confidence threshold cao
- **Không có test images đa dạng** — cần generate thêm

### 10.3 Đề xuất

1. **Cài `opencv-python-headless` + `numpy`** làm optional dependency
2. **Chỉ hỗ trợ KiCad render PNG** trong M24 (không photograph)
3. **Registration:** dùng board bbox từ PCB data + image bbox → affine transform
4. **Component detection:** contour-based, match với footprint bbox
5. **Không dùng deep learning** — rule-based + geometric matching

### 10.4 Câu hỏi cần xác nhận

1. **Cài OpenCV + NumPy** vào venv? (optional dependency)
2. **Chỉ hỗ trợ KiCad render PNG** trong M24? (không photograph)
3. **Registration:** affine transform từ board bbox — OK?
4. **Component detection:** contour-based — OK?
5. **GUI:** thêm panel mới `vision_inspector.py` — OK?

---

**Trạng thái:** Chờ phê duyệt trước PHASE 1.
