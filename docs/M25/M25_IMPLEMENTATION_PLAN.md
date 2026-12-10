# M25 Implementation Plan — Intelligent Placement Feedback Engine

**Ngày:** 2026-12-10
**Trạng thái:** Hoàn thành

---

## 1. Mục tiêu

Xây dựng engine phản hồi placement thông minh: consume inspection findings,
sinh candidate, validate hard constraints, rank và đề xuất thay đổi placement.

Workflow: `Inspect → Diagnose → Generate Candidates → Validate → Rank → Recommend → Revalidate`

---

## 2. Phân phase

| Phase | Nội dung | Module | Tests |
|---|---|---|---|
| 0 | Architecture audit | `docs/M25/M25_ARCHITECTURE_AUDIT.md` | — |
| 1 | Data model | `placement_feedback/models.py` | 25 |
| 2 | Finding interpretation | `placement_feedback/finding_interpreter.py` | (chung) |
| 3 | Candidate generation | `placement_feedback/candidate_generator.py` | 28 |
| 4 | Constraint validation | `placement_feedback/constraint_validator.py` | (chung) |
| 5 | Optimization & ranking | `placement_feedback/optimizer.py` | 21 |
| 6 | Controller | `placement_feedback/controller.py` | 14 |
| 7 | Reporting | `placement_feedback/report.py` | 10 |
| 8 | GUI | `gui/panels/placement_feedback.py` | 9 |
| 9 | Integration & benchmark | `tests/test_m25_integration.py` | 8 |
| 10 | Docs & completion | `docs/M25/*` | — |

**Tổng tests M25:** 115 tests.

---

## 3. Nguyên tắc

1. Hard constraints luôn thắng — candidate vi phạm bị REJECTED.
2. Không sửa PCB gốc — default mode RECOMMEND_ONLY.
3. Không claim cải thiện khi chưa đo — NO_IMPROVEMENT khi metric không đổi.
4. Tái sử dụng M14 (geometry, constraints, routing, thermal, export).
5. M26 có thể consume API ổn định.

---

## 4. M26 compatibility

API ổn định cho M26:

- `interpret_findings(findings)` → feedbacks
- `generate_candidates(feedbacks, footprints, config)` → candidates
- `validate_candidates(candidates, footprints, board, config)` → validations
- `rank_candidates(candidates, ...)` → ranking + Pareto
- `run_placement_feedback(...)` → `PlacementOptimizationResult`
- `write_feedback_output(out_dir, result)` → report files
