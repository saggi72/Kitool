# M25 Architecture Audit — Intelligent Placement Feedback Engine

**Ngày:** 2026-12-09
**Trạng thái:** Hoàn thành Phase 0

---

## 1. Trạng thái repository

| Mục | Giá trị |
|---|---|
| Branch | `main` |
| Commit | `6823238` feat(m24): vision-guided PCB inspection engine |
| Working tree | Sạch |
| Remote | 7 commits ahead `origin/main`, chưa push (theo yêu cầu user) |
| Python | 3.10+ (venv `.venv`) |
| pcbnew | **Available** (KiCad Python interpreter tìm thấy) |
| Tests hiện tại | 1245 passed, pyflakes 0 |

---

## 2. M24 verification

| Capability | Status | Module |
|---|---|---|
| Image Processing | COMPLETE | `vision/image_io.py` |
| Feature Detection | COMPLETE | `vision/feature_detection.py` |
| Image-to-PCB Registration | COMPLETE | `vision/registration.py` |
| Component Recognition | COMPLETE | `vision/component_match.py` |
| Functional Region Analysis | COMPLETE | `vision/region_analysis.py` |
| Visual Inspection | COMPLETE | `vision/inspection.py` |
| Reference Comparison | COMPLETE | `vision/reference_compare.py` |
| Inspection Findings API | COMPLETE | `VisualInspectionFinding` (rule_id, category, severity, status, evidence, confidence, suggested_action) |
| Report Generation | COMPLETE | `vision/report.py` |
| GUI Integration | COMPLETE | `gui/panels/vision_inspector.py` |

**Kết luận:** M24 hoàn chỉnh. M25 có thể consume `VisualInspectionFinding` trực tiếp.

---

## 3. Placement Engine audit (M14)

### 3.1 Module tái sử dụng được

| Module | Nội dung | Dùng cho M25 |
|---|---|---|
| `autolayout/models.py` | `PlacementComponent`, `ComponentPlacement`, `PlacementSolution`, `CandidateScore`, `OptimizationConfig`, `CoordinateAdapter` | Data model + solution |
| `autolayout/geometry.py` | `Rect`, `footprint_rect`, `rotated_bounds`, `check_geometry` | Hard constraint geometry |
| `autolayout/constraints.py` | `evaluate_hard_constraints`, `evaluate_soft_constraints`, `ConstraintResult` | Hard/soft validation |
| `autolayout/routing.py` | `estimate_routing` (airwire theo net) | Routing objective |
| `autolayout/power.py` | `estimate_thermal` | Thermal objective |
| `autolayout/zones.py` | `allocate_zones`, `ZoneAllocation` | Region assignment |
| `autolayout/groups.py` | `build_placement_groups`, `group_membership` | Group translation |
| `autolayout/export.py` | `export_solution` (pcbnew apply, source không đổi) | Working copy |
| `autolayout/ranking.py` | `rank_candidates` | Ranking pattern |
| `pcb/review/data_analyzer.py` | `analyze_pcb` → `PCBAnalysisModel` (footprints + courtyard + pads + nets) | Board state |
| `pcb/review/engine.py` | `run_pcb_review` | Revalidation |
| `pcb/review/findings.py` | `PCBFinding` (rule_id PLC-*, CON-*, ...) | Finding input |
| `pcb/pcb_parser.py` | `parse_pcb` (không cần pcbnew) | Fallback board read |

### 3.2 Missing functionality (M25 phải xây)

| Thiếu | Mô tả |
|---|---|
| Finding interpretation | Chưa có lớp phân loại finding → actionable feedback |
| Dependency analysis | Chưa có phân tích component đi kèm (decoupling ↔ IC) từ net |
| Candidate generation | Optimizer M14 chỉ là simulated annealing toàn board, không sinh candidate có kiểm soát theo finding |
| Hard constraint validation theo candidate | Có `evaluate_hard_constraints` nhưng chưa có validator cho từng candidate đơn lẻ |
| Pareto ranking | M14 ranking là single-score |
| Change set + rollback | Chưa có |
| Controller với mode RECOMMEND_ONLY/PREVIEW/APPLY | Chưa có |
| Placement feedback GUI | Chưa có |

### 3.3 Integration points

```
M24 VisualInspectionFinding ─┐
M13 PCBFinding (PLC-*, CON-*) ─┤
                               ▼
                    [M25 finding_interpreter]
                               ▼
                    [M25 candidate_generator]  ← PCBAnalysisModel (analyze_pcb)
                               ▼
                    [M25 constraint_validator] ← autolayout.geometry/constraints
                               ▼
                    [M25 optimizer + Pareto]   ← autolayout.routing/power
                               ▼
                    [M25 controller]           ← autolayout.export (working copy)
                               ▼
                    [M25 report] + GUI panel
```

### 3.4 Compatibility risks

| Risk | Mitigation |
|---|---|
| `analyze_pcb` cần pcbnew | pcbnew available; fallback `parse_pcb` cho test không cần KiCad |
| `export_solution` cần pcbnew | Test integration đánh dấu skip nếu không có |
| Courtyard thiếu ở một số footprint | Candidate generation bỏ qua component không có geometry, ghi NOT_VERIFIED |
| Net data từ pad (không cần schematic) | Dependency analysis dùng pad nets từ `PCBAnalysisModel.footprints` |

---

## 4. Kiến trúc M25 đề xuất

Package mới: `src/phase1/pcb/placement_feedback/`

| Module | Nội dung |
|---|---|
| `models.py` | `PlacementFeedback`, `PlacementCandidate`, `PlacementChangeSet`, `PlacementOptimizationResult`, statuses |
| `finding_interpreter.py` | Phân loại finding → feedback; dependency analysis từ net |
| `candidate_generator.py` | Local translation, group translation, group repositioning, rotation, region assignment; giới hạn cấu hình |
| `constraint_validator.py` | Hard constraint per candidate; routing impact; electrical preservation |
| `optimizer.py` | Multi-objective scoring, Pareto ranking, baseline comparison |
| `controller.py` | Orchestrator: RECOMMEND_ONLY / PREVIEW / APPLY_TO_WORKING_COPY / VALIDATE_ONLY |
| `report.py` | JSON / Markdown / HTML |
| `gui/panels/placement_feedback.py` | GUI panel |

**Nguyên tắc:**
- Hard constraints luôn thắng; candidate vi phạm bị reject.
- Không sửa PCB gốc; working copy qua `export_solution`.
- Không force match/improvement; NOT_VERIFIED khi thiếu dữ liệu.
- M26 có thể consume API: finding input → feedback → candidates → validation → ranking → change set → result.

---

## 5. Ưu tiên triển khai

1. **P0:** models, finding_interpreter, candidate_generator, constraint_validator, working-copy safety.
2. **P1:** optimizer + Pareto, controller, integration tests, benchmark.
3. **P2:** GUI panel, report HTML.

---

## 6. Kết luận

Kiến trúc an toàn để triển khai M25. Không có blocker nghiêm trọng.
pcbnew available cho integration test thật. Tiến hành Phase 1.
