# M25 Test Plan — Intelligent Placement Feedback Engine

**Ngày:** 2026-12-10
**Trạng thái:** Hoàn thành

---

## 1. Tổng quan

| Test file | Nội dung | Số test |
|---|---|---|
| `test_m25_models.py` | Data model + finding interpretation | 25 |
| `test_m25_candidates.py` | Candidate generation + constraint validation | 28 |
| `test_m25_optimizer.py` | Multi-objective + Pareto ranking | 21 |
| `test_m25_controller.py` | Controller workflow + modes | 14 |
| `test_m25_report.py` | JSON/MD/HTML + working-copy safety | 10 |
| `test_m25_gui.py` | GUI panel (pytest-qt headless) | 9 |
| `test_m25_integration.py` | Pipeline trên demo board thật (pcbnew) | 8 |
| `test_m25_apply.py` | Apply changeset vào working copy (pcbnew) | 8 |
| **Tổng** | | **123** |

---

## 2. Unit tests

### 2.1 Data model
- Validation classification/kind/status/mode
- Delta tính đúng
- Serialization to_dict
- Timestamp tự sinh

### 2.2 Finding interpretation
- PASS → INFORMATIONAL
- NOT_VERIFIED → MANUAL_REVIEW
- Electrical category → NOT_ACTIONABLE
- Placement rule + confidence cao → ACTIONABLE
- Confidence thấp → MANUAL_REVIEW
- Duck typing với PCBFinding-like object
- Dependency groups: shared signal net, power net không group

### 2.3 Candidate generation
- Local: sinh đúng số, bán kính bounded, skip locked/missing
- Group: rigid body, skip nếu member locked
- Rotation: bước 90°, wrap 360°
- Region: tiến về tâm, candidate cuối tại tâm
- Dispatcher: skip non-actionable, đúng kind theo category
- Deduplication

### 2.4 Constraint validation
- VALID khi không vi phạm
- UNKNOWN_COMPONENT, LOCKED, COLLISION, BOARD_BOUNDARY, MOVE_TOO_LARGE
- Không geometry → VALID + warning
- Stamping status lên candidate

### 2.5 Optimization
- Từng objective có/không có data
- Total = weighted sum
- Ranking skip rejected
- Best = total thấp nhất
- Pareto: dominated bị loại, trade-off giữ lại
- Custom weights, max_candidates limit

### 2.6 Controller
- 4 mode hoạt động đúng
- No findings → NOT_VERIFIED
- Non-actionable → INFEASIBLE
- Locked → không sinh candidate
- Baseline metrics đo đúng
- Không claim cải thiện sai
- Preview payload

### 2.7 Reporting
- JSON/MD/HTML ghi đúng
- HTML escape
- Output set đủ file
- Source PCB không bị sửa
- Changeset ghi đúng change

### 2.8 Apply
- Changeset → solution conversion
- Same path rejected
- Empty changeset rejected
- Export thật: source không đổi, position đúng, unknown ref skipped, footprints preserved

---

## 3. Integration tests

Trên 3 demo board thật (`power_module`, `control_module`, `signal_module`):

- Pipeline chạy end-to-end, source PCB không đổi
- Candidate có validation status
- Report ghi đủ file
- Locked footprint không bao giờ bị target

**Skip condition:** pcbnew không available.

---

## 4. Regression

- Full suite: 1368 passed (1245 baseline + 123 M25)
- Pyflakes: 0
- `test_m11_window.py` cập nhật 14→15 tabs

---

## 5. Benchmark

`tests/demo_circuits/benchmark_placement_feedback.py`:

| Board | Valid% | Execution | Base (mm) | Opt (mm) | Improved |
|---|---|---|---|---|---|
| power_module | 37.5% | NO_IMPROVEMENT | 8.70 | 8.70 | False |
| control_module | 100% | COMPLETED | 6.35 | 6.16 | True |
| signal_module | 100% | COMPLETED | 11.04 | 10.83 | True |

Mean runtime: 1092 ms/board.

---

## 6. Tiêu chí đạt

- [x] Hard constraint vi phạm → REJECTED, không lọt ranking
- [x] Locked component không bao giờ move
- [x] Source PCB không bị sửa (verified bằng byte compare)
- [x] Không claim cải thiện khi metric không đổi
- [x] NOT_VERIFIED không bị biến thành PASS
- [x] Full regression pass
