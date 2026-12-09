# M21 Implementation Report — Pipeline Integration & Code Quality

**Ngày:** 2026-12-09  
**Milestone:** M21  
**Trạng thái:** Hoàn thành

---

## 1. M21.1 — Track Sizing Integration into M13

### 1.1 Kiến trúc tích hợp

```
phase1 pcb-review <schematic> --pcb <board> [--copper-oz 2oz] [--net-currents currents.json]
  │
  ├─ _cmd_pcb_review() [cli.py]
  │   ├─ Đọc --net-currents JSON → dict[str, float]
  │   └─ AnalysisOptions(pcb_net_currents=..., pcb_copper_oz=...)
  │
  ├─ run_pipeline() → _stage_pcb_review() [runner.py]
  │   └─ run_pcb_review(..., net_currents=..., copper_oz=...)
  │
  └─ run_pcb_review() [pcb/review/engine.py]
      ├─ analyze_pcb() → PCBAnalysisModel
      │   └─ read_copper_thickness_mm() — parse S-expression stackup
      │
      ├─ 8 REVIEW_MODULES (không đổi)
      │
      ├─ run_track_sizing_review() [MỚI — track_sizing_review.py]
      │   ├─ PCBTrack → TrackInfo, PCBVia → ViaInfo
      │   ├─ copper_oz_from_thickness() — map 0.035mm → "1oz"
      │   ├─ check_routing_rules() — IPC-2221B (không đổi công thức)
      │   └─ RoutingRuleResult → PCBFinding (TS-xxx, CAT_TRACK_SIZING)
      │
      ├─ KiCad DRC (không đổi)
      └─ AI review (không đổi)
```

### 1.2 File thay đổi

| File | Thay đổi |
|---|---|
| `src/phase1/pcb/review/track_sizing_review.py` | **MỚI** — adapter track_sizing → PCBFinding |
| `src/phase1/pcb/review/findings.py` | Thêm `CAT_TRACK_SIZING = "TRACK_SIZING"` |
| `src/phase1/pcb/review/data_analyzer.py` | Thêm `copper_thickness_mm` field + `read_copper_thickness_mm()` + `_sexp_block()` |
| `src/phase1/pcb/review/engine.py` | Thêm `run_track_sizing_review()` vào pipeline, tham số mới |
| `src/phase1/pcb/review/__init__.py` | Export `CAT_TRACK_SIZING`, `run_track_sizing_review` |
| `src/phase1/pcb/review/report.py` | Thêm `track_sizing_report.json` + HTML section 14 |
| `src/phase1/cli.py` | Thêm `--copper-oz`, `--net-currents` cho pcb-review |
| `src/phase1/orchestration/runner.py` | Thêm `pcb_net_currents`, `pcb_copper_oz` vào AnalysisOptions |
| `tests/test_m21_track_sizing_integration.py` | **MỚI** — 27 tests |

### 1.3 Copper thickness handling

**Nguồn dữ liệu (ưu tiên giảm dần):**
1. CLI `--copper-oz` (explicit)
2. Board stackup S-expression (`(layer "F.Cu" (thickness 0.035))`)
3. Không có → NOT_VERIFIED

**Mapping:** `copper_oz_from_thickness()` map thickness → weight chuẩn nếu trong 20% tolerance. 0.035mm → "1oz", 0.070mm → "2oz".

**Bằng chứng:**
- `ecc83`, `interf_u`, `stickhub` → 0.035mm → "1oz"
- `power_module` (pcbnew-generated) → không có stackup → None → NOT_VERIFIED

### 1.4 Current và voltage evidence

**Nguyên tắc:** Không tự suy luận từ tên net/linh kiện. Chỉ dùng dữ liệu có nguồn gốc:
- `--net-currents currents.json` — file JSON do người dùng cung cấp
- Không có → TS-001 NOT_VERIFIED

**Không có giá trị mặc định không bằng chứng.**

### 1.5 Rule ID và category

| Track sizing rule | PCB finding rule ID | Category |
|---|---|---|
| RT-001 (current capacity) | **TS-001** | TRACK_SIZING |
| RT-002 (net class minimum) | **TS-002** | TRACK_SIZING |
| RT-003 (voltage spacing) | **TS-003** | TRACK_SIZING |
| RT-004 (via drill) | **TS-004** | TRACK_SIZING |
| RT-005 (length matching) | **TS-005** | TRACK_SIZING |
| RT-006 (board minimum) | **TS-006** | TRACK_SIZING |

**Không trùng với:** PWR-xxx (power review), RTG-xxx (routing quality), DRC-xxx (KiCad DRC).

### 1.6 Kết quả thực tế

**interf_u (KiCad demo, 1oz copper):**
```
track_sizing findings: 11
  TS-001 NOT_VERIFIED (thiếu current)
  TS-002 WARNING ×7 (track < net class)
  TS-003 NOT_VERIFIED (thiếu voltage)
  TS-004 NOT_VERIFIED (thiếu via drill minimum)
  TS-005 NOT_VERIFIED (thiếu matched-length nets)
```

**ecc83 (KiCad demo, 1oz copper):**
```
track_sizing findings: 4
  TS-001/003/004/005 NOT_VERIFIED
```

**Với --net-currents {"VCC": 2.0} --copper-oz 1oz:**
```
TS-001 FAIL: VCC 0.4mm < 1.0mm required cho 2A
```

---

## 2. M21.2 — Acceptance Checklist Update

### 2.1 M01 — KiCad major version validation

**Bằng chứng:**
- `pic_programmer.kicad_sch` (KiCad 10 demo): `generator_version "10.0"`, file version 20260101
- Pipeline chạy COMPLETED với kicad-cli 10.0.7
- ERC 0 lỗi, BOM 56 rows, 63 components

**Kết quả:** Tick PASS với evidence ghi trong checklist.

### 2.2 M05 — User override

**Trạng thái:** Chưa hoàn thành, giữ `[ ]`  
**Ghi chú:** `Deferred to M22 — User Override for Functional Block Assignment.`

---

## 3. M21.3 — Pyflakes Cleanup

### 3.1 Baseline → Final

| Nhóm | Baseline | Final |
|---|---|---|
| `src/` | 92 | **0** |
| `tests/` | 57 | **0** |
| **Tổng** | **149** | **0** |

### 3.2 Phương pháp

1. **Script tự động** (`remove_unused_imports.py`) — xóa import đơn giản (single-name hoặc trong parenthesised block)
2. **Thủ công** — biến local không dùng, import phức tạp

### 3.3 Nhóm đã dọn

| Nhóm | Số lượng | Ví dụ |
|---|---|---|
| Import thừa src/ | 68 | `asdict`, `is_dataclass`, findings constants |
| Biến thừa src/ | 24 | `ground_nets`, `power_nets`, `by_ref` |
| Import thừa tests/ | 53 | `json`, `shutil`, `tempfile`, `pytest` |
| Biến thừa tests/ | 4 | `code`, `data`, `ids`, `temp_dir` |

### 3.4 Nguyên tắc

- Không xóa logic chỉ để mất warning
- Không xóa public exports
- Không suppress hàng loạt
- Chạy test sau mỗi nhóm

---

## 4. M21.4 — Full Regression

### 4.1 Test suite

```
897 passed in 365.13s (0:06:05)
```

| Nhóm | Số test |
|---|---|
| Baseline (M01–M20) | 870 |
| M21 mới | 27 |
| **Tổng** | **897** |

### 4.2 PCB regression — 3 demo boards

| Board | Routing | DRC | Kết quả |
|---|---|---|---|
| `power_module` | 100% (6/6) | PASS, 0 mới | Không đổi |
| `control_module` | 100% (8/8) | PASS, 0 mới | Không đổi |
| `signal_module` | 100% (8/8) | PASS, 0 mới | Không đổi |

### 4.3 Track sizing regression

| Board | Copper | Findings | Kết quả |
|---|---|---|---|
| `interf_u` | 0.035mm (1oz) | 11 | Hoạt động |
| `ecc83` | 0.035mm (1oz) | 4 | Hoạt động |
| `power_module` | None | NOT_VERIFIED | Đúng logic |

---

## 5. Backward Compatibility

| Hạng mục | Trạng thái |
|---|---|
| Public API `run_pcb_review()` | Tương thích — tham số mới có default |
| `PCBAnalysisModel` | Tương thích — field mới có default |
| Report schema | Tương thích — thêm category, không xóa |
| CLI behavior | Tương thích — thêm option, không đổi cũ |
| Track sizing formula | Không đổi — 41 tests bảo vệ |
| Existing M13 rules | Không đổi — 78 tests pass |
