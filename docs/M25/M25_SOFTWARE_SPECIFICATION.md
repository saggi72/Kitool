# M25 Software Specification — Intelligent Placement Feedback Engine

**Ngày:** 2026-12-10
**Trạng thái:** Hoàn thành

---

## 1. Data Model

Package: `src/phase1/pcb/placement_feedback/models.py`

| Model | Mục đích | Trường chính |
|---|---|---|
| `PlacementFeedback` | Feedback từ finding | feedback_id, source_inspection_id, affected_components, failure_category, severity, description, evidence, confidence, target_region, suggested_action, classification, status |
| `PlacementCandidate` | Một đề xuất vị trí | candidate_id, component_reference, kind, original/candidate x/y/rotation, affected_components, triggering_findings, constraint_results, objective_scores, total_score, confidence, status, rejection_reason |
| `PlacementChangeSet` | Tập thay đổi + rollback | changeset_id, source_board_hash, candidate_board_hash, changes, validation_results, rollback_reference, creation_timestamp, status |
| `PlacementOptimizationResult` | Kết quả một lần chạy | optimization_id, input_board, input_findings, feedbacks, generated/rejected candidates, selected_candidate, pareto_front, changeset, baseline/optimized metrics, improvement_summary, unresolved_findings, execution_status, mode, elapsed_s, stopping_reason |

**Đơn vị:** tất cả tọa độ là mm trong KiCad board frame (Y hướng xuống),
cùng frame với M14 auto-layout.

**Statuses:**
- Feedback class: ACTIONABLE, INFORMATIONAL, MANUAL_REVIEW, BLOCKED, NOT_ACTIONABLE
- Candidate: VALID, REJECTED, NOT_VERIFIED
- Execution: COMPLETED, PARTIAL, NO_IMPROVEMENT, INFEASIBLE, NOT_VERIFIED
- Mode: RECOMMEND_ONLY, PREVIEW, APPLY_TO_WORKING_COPY, VALIDATE_ONLY

---

## 2. Finding Interpretation

Package: `finding_interpreter.py`

**Classification rules (theo thứ tự ưu tiên):**

| Điều kiện | Class |
|---|---|
| status PASS/NOT_APPLICABLE/WAIVED/INFO | INFORMATIONAL |
| status NOT_VERIFIED | MANUAL_REVIEW |
| category ELECTRICAL/POWER_INTEGRITY/SIGNAL_INTEGRITY/TRACK_SIZING | NOT_ACTIONABLE |
| rule VIS-002/003/007/009 | MANUAL_REVIEW |
| rule VIS-004/005, PLC-002/003/005 + confidence ≥ 0.5 | ACTIONABLE |
| category functional_region/FUNCTIONAL_ZONE/PLACEMENT/component_presence/CONNECTIVITY + confidence ≥ 0.5 | ACTIONABLE |
| status FAIL còn lại | MANUAL_REVIEW |

**Duck typing:** đọc `rule_id`, `category`, `status`, `confidence`,
`components`/`component`/`subject`, `evidence`, `suggested_action`/
`recommended_action` — hoạt động với cả `VisualInspectionFinding` (M24)
và `PCBFinding` (M13).

**Dependency analysis:** `dependency_groups()` nhóm component theo net
tín hiệu chia sẻ (pad nets). Net nguồn (GND/VCC/VDD/3V3/5V/VBUS) không
tạo dependency.

---

## 3. Candidate Generation

Package: `candidate_generator.py`

| Kind | Mô tả | Dùng khi |
|---|---|---|
| LOCAL_TRANSLATION | Dịch chuyển trong bán kính cục bộ | Mặc định |
| GROUP_TRANSLATION | Dịch nhóm rigid body | component_presence/CONNECTIVITY |
| GROUP_REPOSITION | Nhóm sang anchor khác | (reserved) |
| ROTATION | Xoay footprint theo bước | Mặc định (kèm local) |
| REGION_ASSIGNMENT | Tiến về tâm vùng chức năng | functional_region/FUNCTIONAL_ZONE |

**Giới hạn cấu hình (`GenerationConfig`):**
- max_candidates_per_component = 8
- max_candidates_per_group = 6
- max_search_radius_mm = 10.0
- step_mm = 2.0
- max_rotation_alternatives = 3
- rotation_step_deg = 90.0
- max_total_candidates = 200

**Locked/DNP:** không bao giờ sinh candidate. Nhóm chứa member locked bị
skip toàn bộ.

**Deduplication:** `deduplicate_candidates()` loại candidate trùng vị trí
+ rotation (tolerance 0.01 mm).

---

## 4. Constraint Validation

Package: `constraint_validator.py`

**Hard constraints (vi phạm → REJECTED):**

| Kind | Kiểm tra |
|---|---|
| UNKNOWN_COMPONENT | Component tồn tại trên board |
| LOCKED | Component không locked/DNP |
| MOVE_TOO_LARGE | delta ≤ max_move_mm (mặc định 50 mm) |
| BOARD_BOUNDARY | Courtyard nằm trong board outline |
| COLLISION | Courtyard không giao footprint khác (clearance cấu hình) |

**Không có geometry:** candidate VALID kèm warning "not verified" cho
boundary/collision — trung thực, không giả định.

**Routing impact:** chỉ estimate (airwire), không verify route thật.

---

## 5. Optimization Algorithm

Package: `optimizer.py`

**Objectives (cost thấp = tốt):**

| Objective | Công thức | Scale |
|---|---|---|
| grouping | mean distance đến group members / 30 mm | 0..1 |
| routing | (airwire before − after) / 100 mm → 0.5 − x/2 | 0..1 |
| congestion | neighbours trong 10 mm / 10 | 0..1 |
| region | distance đến region centre / 50 mm | 0..1 |
| visual | deviation từ reference / 30 mm | 0..1 |

**Weighted sum:** `J = Σ w_i × cost_i`. Objective không có data bị loại
khỏi tổng (không gán điểm tùy tiện). Weight mặc định: grouping 1.0,
routing 1.0, congestion 0.5, region 1.0, visual 0.3.

**Pareto:** candidate không bị dominated trên mọi objective chia sẻ.
`pareto_front()` giữ nhiều candidate non-dominated.

**Selection:** controller chọn candidate có cải thiện metric đo được tốt
nhất trong top ranked (max_changes_per_iteration); nếu không có → báo
NO_IMPROVEMENT.

---

## 6. Controller

Package: `controller.py`

**Workflow:**
1. Interpret findings → feedbacks
2. Đo baseline metrics (group dispersion)
3. Generate candidates (chỉ ACTIONABLE)
4. Validate hard constraints
5. Rank + Pareto
6. Chọn candidate + build change set
7. Đo optimized metrics + improvement summary
8. Quyết định execution status

**Modes:**
- RECOMMEND_ONLY (mặc định): chỉ đề xuất
- PREVIEW: kèm preview payload cho GUI
- APPLY_TO_WORKING_COPY: changeset sẵn sàng cho `apply_changeset()`
- VALIDATE_ONLY: chỉ đo baseline, không sinh candidate

**Stop conditions:** không finding, không candidate, tất cả rejected,
không rank được, không cải thiện.

---

## 7. Working Copy Application

Package: `apply.py`

- `changeset_to_solution()`: chuyển changeset → M14 `PlacementSolution`
- `apply_changeset()`: gọi `export_solution` (pcbnew), source không đổi
- Output path phải khác source path
- Verify source_footprints == output_footprints sau save

---

## 8. Reporting

Package: `report.py`

Output vào `<out_dir>/placement_feedback/`:
- `placement_feedback.json`
- `placement_feedback.md`
- `placement_feedback_report.html`

Report giữ mọi rejected candidate kèm lý do; không che NOT_VERIFIED hay
NO_IMPROVEMENT.

---

## 9. GUI

Panel: `gui/panels/placement_feedback.py` — tab "Placement Feedback"

- Feedback table (filter theo class)
- Candidate table (filter theo status, màu theo VALID/REJECTED)
- Preview scene: vị trí gốc (xám) → đề xuất (xanh), đường nét đứt
- Detail panel: objectives, score, rejection reason

GUI chỉ gọi service (controller); không chứa thuật toán placement.

---

## 10. M26 API

```python
from phase1.pcb.placement_feedback import (
    interpret_findings,       # findings → feedbacks
    generate_candidates,      # feedbacks → candidates
    validate_candidates,      # candidates → validations
    rank_candidates,          # candidates → ranking + Pareto
    run_placement_feedback,   # full workflow
    apply_changeset,          # changeset → working copy
    write_feedback_output,    # result → report files
)
```
