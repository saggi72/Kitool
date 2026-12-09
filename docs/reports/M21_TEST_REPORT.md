# M21 Test Report — Pipeline Integration & Code Quality

**Ngày:** 2026-12-09  
**Milestone:** M21

---

## 1. Test Execution

### 1.1 Full suite

**Command:** `python -m pytest -q --no-header`

**Kết quả:** **897 passed in 365.13s (0:06:05)**

| Nhóm | Số test | Trạng thái |
|---|---|---|
| Baseline M01–M20 | 870 | PASS |
| M21 track sizing integration | 27 | PASS |
| **Tổng** | **897** | **PASS** |

### 1.2 Pyflakes

**Command:** `python -m pyflakes src tests`

**Kết quả:** **0 warnings** (exit 0)

| Nhóm | Baseline | Final |
|---|---|---|
| `src/` | 92 | 0 |
| `tests/` | 57 | 0 |

---

## 2. M21.1 Test Coverage — 27 tests

### 2.1 Copper weight detection (6 tests)

| Test | Nội dung | Kết quả |
|---|---|---|
| `test_copper_oz_1oz` | 0.035mm → "1oz" | PASS |
| `test_copper_oz_2oz` | 0.070mm → "2oz" | PASS |
| `test_copper_oz_half_oz` | 0.0175mm → "0.5oz" | PASS |
| `test_copper_oz_missing` | None/0 → None | PASS |
| `test_copper_oz_non_standard` | 0.5mm → None | PASS |
| `test_copper_oz_within_tolerance` | 0.038mm → "1oz" | PASS |

### 2.2 Adapter result → finding (11 tests)

| Test | Nội dung | Kết quả |
|---|---|---|
| `test_adapter_fail_becomes_finding` | Track nhỏ → TS-001 FAIL | PASS |
| `test_adapter_pass_is_not_a_finding` | PASS không report | PASS |
| `test_adapter_missing_current_not_verified` | Thiếu current → NOT_VERIFIED | PASS |
| `test_adapter_missing_copper_not_verified` | Thiếu copper → NOT_VERIFIED | PASS |
| `test_adapter_explicit_copper_overrides_stackup` | CLI override | PASS |
| `test_adapter_net_class_minimum` | TS-002 WARNING | PASS |
| `test_adapter_board_minimum` | TS-006 WARNING | PASS |
| `test_adapter_via_drill` | TS-004 WARNING | PASS |
| `test_adapter_rule_ids_do_not_collide` | TS-xxx không trùng | PASS |
| `test_adapter_no_duplicate_findings` | ID unique | PASS |

### 2.3 Copper thickness from file (3 tests)

| Test | Nội dung | Kết quả |
|---|---|---|
| `test_read_copper_thickness_from_stackup` | Parse S-expression | PASS |
| `test_read_copper_thickness_missing_stackup` | Không có → None | PASS |
| `test_read_copper_thickness_missing_file` | File không tồn tại → None | PASS |

### 2.4 Full review through engine (5 tests)

| Test | Nội dung | Kết quả |
|---|---|---|
| `test_full_review_has_track_sizing_module` | Module chạy | PASS |
| `test_full_review_copper_thickness_detected` | 0.035mm | PASS |
| `test_full_review_with_currents` | TS-001 FAIL với current | PASS |
| `test_full_review_existing_rules_unchanged` | 8 module cũ vẫn chạy | PASS |
| `test_review_output_has_track_sizing_report` | File report | PASS |

### 2.5 CLI integration (3 tests)

| Test | Nội dung | Kết quả |
|---|---|---|
| `test_cli_pcb_review_runs_track_sizing` | CLI tạo report | PASS |
| `test_cli_pcb_review_with_net_currents` | --net-currents | PASS |
| `test_cli_pcb_review_bad_net_currents` | JSON hỏng → exit 1 | PASS |

---

## 3. Regression Tests

### 3.1 M13 PCB review (không đổi)

**Command:** `python -m pytest tests/test_m13_pcb_review.py -q`

**Kết quả:** 37 passed

### 3.2 M18 Track sizing (không đổi)

**Command:** `python -m pytest tests/test_m18_track_sizing.py -q`

**Kết quả:** 41 passed

### 3.3 M13 + M18 cùng nhau

**Kết quả:** 78 passed

---

## 4. PCB Regression — 3 demo boards

**Command:**
```bash
phase1 flow tests/demo_circuits/<name>.kicad_sch \
  --pcb tests/demo_circuits/<name>.kicad_pcb \
  --route --no-analysis --no-erc --no-bom \
  --output output/<name>-pcb --step 0.25 --time-limit 180
```

| Board | Net nối | Hoàn thành | Chiều dài | Via | DRC |
|---|---|---|---|---|---|
| `power_module` | 6/6 | 100% | 280.4 mm | 15 | PASS, 0 mới |
| `control_module` | 8/8 | 100% | 250.9 mm | 15 | PASS, 0 mới |
| `signal_module` | 8/8 | 100% | 296.8 mm | 15 | PASS, 0 mới |

**Kết luận:** Không regression so với baseline.

---

## 5. Track Sizing Regression

### 5.1 interf_u (KiCad demo)

**Command:**
```bash
phase1 pcb-review interf_u.kicad_sch --pcb interf_u.kicad_pcb --output out
```

**Kết quả:**
- Copper thickness: 0.035mm (1oz) — đọc đúng từ stackup
- Track sizing findings: 11
  - TS-001 NOT_VERIFIED (thiếu current)
  - TS-002 WARNING ×7
  - TS-003/004/005 NOT_VERIFIED

### 5.2 ecc83 (KiCad demo)

**Kết quả:**
- Copper thickness: 0.035mm (1oz)
- Track sizing findings: 4 (TS-001/003/004/005 NOT_VERIFIED)

### 5.3 power_module (pcbnew-generated)

**Kết quả:**
- Copper thickness: None (không có stackup)
- TS-001 NOT_VERIFIED (đúng logic — không tự giả định copper weight)

---

## 6. Những gì chưa xác minh được

| Hạng mục | Lý do | Trạng thái |
|---|---|---|
| Track sizing với current thật | Cần dữ liệu dòng điện từ datasheet | NOT_VERIFIED |
| Voltage spacing | Cần dữ liệu điện áp net | NOT_VERIFIED |
| Length matching | Cần net cần match length | NOT_VERIFIED |
| Via drill minimum | Cần thông số nhà sản xuất | NOT_VERIFIED |

**Đây là hành vi đúng:** thiếu dữ liệu → NOT_VERIFIED, không PASS giả.

---

## 7. Kết luận

| Hạng mục | Kết quả |
|---|---|
| Full test suite | **897 passed** |
| Pyflakes | **0 warnings** |
| M13 regression | 78 passed |
| PCB regression | 3/3 boards 100%, DRC PASS |
| Track sizing integration | Hoạt động trên 3 board thật |
| Backward compatibility | Không phá vỡ API cũ |
