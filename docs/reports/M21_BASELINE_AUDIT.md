# M21 Baseline Audit — Architecture & Code Quality

**Ngày audit:** 2026-12-09  
**Milestone:** M21 — Pipeline Integration & Code Quality  
**Trạng thái:** STEP 1 hoàn thành (chỉ phân tích, chưa sửa code)

---

## 1. Repository Architecture

### 1.1 Cấu trúc hiện tại

```
Kitool/
├── src/phase1/          180 file Python, ~1100 KB
│   ├── ai/              AI providers (Ollama, LM Studio, OpenAI-compat, file)
│   ├── blocks/          Phân khối chức năng
│   ├── circuit/         Phân tích topology mạch
│   ├── config/          YAML config (đã chuyển vào package)
│   ├── gui/             PyQt6 desktop app
│   ├── kicad_flow/      ERC, BOM, flow end-to-end (M16)
│   ├── knowledge/       Knowledge base, SQLite
│   ├── model/           Unified model, consistency
│   ├── orchestration/   Pipeline staged (M08)
│   ├── pcb/             PCB layout, review, autolayout, autorouting
│   │   ├── review/      M13 PCB review (8 module + DRC)
│   │   ├── autolayout/  M14 auto-layout
│   │   ├── autorouting/ M15 auto-routing
│   │   └── track_sizing.py  M18 track sizing (độc lập)
│   ├── pin_logic/       Pin Logic YAML
│   ├── reporting/       Output generation
│   ├── review/          M10 design review
│   ├── understanding/   M09 circuit understanding
│   └── validation/      M07 validation
├── tests/               46 file test, 870 tests
├── docs/                16 file Markdown
├── result/              Báo cáo + 3 mạch demo + ảnh
├── output/              Kết quả phân tích (đã track)
└── demo_projects/       5 board KiCad thật + generated
```

### 1.2 Entry points

| Entry point | File | Chức năng |
|---|---|---|
| CLI | `src/phase1/cli.py` | 16 command: analyze, understand, review, layout, pcb-review, autolayout, route, erc, bom, flow, validate, export, inspect, config, doctor, gui |
| Pipeline | `src/phase1/orchestration/runner.py` | `run_pipeline()` staged execution |
| PCB Review | `src/phase1/pcb/review/engine.py` | `run_pcb_review()` |

---

## 2. M13 PCB Review Pipeline — Data Flow thực tế

### 2.1 Luồng hiện tại

```
CLI: phase1 pcb-review <schematic> --pcb <board.kicad_pcb>
  │
  ├─ _cmd_pcb_review() [cli.py:222]
  │   └─ AnalysisOptions(enable_pcb_review=True, pcb_path=...)
  │
  ├─ run_pipeline() [orchestration/runner.py:505]
  │   ├─ ... (config, export, parse, pin_logic, classify, topology, blocks, ai, validation, graph, consistency, unified_model)
  │   ├─ knowledge, knowledge_rules, topology_understanding, knowledge_graph, ai_reasoning
  │   ├─ design_review (M10)
  │   ├─ layout_preparation (M12)
  │   └─ _stage_pcb_review() [runner.py:443]
  │       └─ run_pcb_review(pcb_path, context, zones, groups, board, kicad_cli, ai_config)
  │
  └─ run_pcb_review() [pcb/review/engine.py:77]
      ├─ analyze_pcb(pcb_path) → PCBAnalysisModel
      │   └─ PCBNewBridge.extract() → pcbnew subprocess → JSON
      │
      ├─ PCBFindingCollector()
      │
      ├─ REVIEW_MODULES (8 module, chạy tuần tự):
      │   ├─ connectivity  → run_connectivity_review(model, context, collector)
      │   ├─ placement     → run_placement_review(model, collector)
      │   ├─ zone          → run_zone_review(model, zones, groups, board, collector)
      │   ├─ power         → run_power_review(model, collector, net_currents)
      │   ├─ thermal       → run_thermal_review(model, collector)
      │   ├─ routing       → run_routing_review(model, collector)
      │   ├─ dfm           → run_dfm_review(model, collector)
      │   └─ signal        → run_signal_review(model, collector)
      │
      ├─ KiCad DRC (nếu run_drc=True)
      │   └─ run_kicad_drc() → drc_to_findings()
      │
      ├─ AI review (nếu ai_config.enabled)
      │
      └─ PCBReviewResult(findings, drc_report, module_findings, severity_counts, status_counts)
```

### 2.2 Finding model

`PCBFinding` [pcb/review/findings.py:66]:
- `finding_id` — unique, auto-assigned (`PCB-<rule_id>-<subject>`)
- `rule_id` — ví dụ `RTG-001`, `PWR-007`, `DRC-<type>`
- `category` — CONNECTIVITY, PLACEMENT, POWER_INTEGRITY, ROUTING, ...
- `severity` — CRITICAL, ERROR, WARNING, INFO
- `status` — PASS, FAIL, WARNING, INFO, NOT_VERIFIED, NEEDS_REVIEW, NOT_APPLICABLE, WAIVED
- `evidence` — list[str]
- `rationale`, `recommended_action`, `confidence`, `verification_method`, `provenance`

`PCBFindingCollector.add()` tự động dedupe ID (thêm `-2`, `-3` nếu trùng).

### 2.3 Report output

`write_pcb_review_output()` [pcb/review/report.py:76] ghi 15 file vào `<analysis>/pcb_review/`:
- `pcb_analysis.json` — model đầy đủ
- 9 file theo category (connectivity, placement, zone, power, thermal, routing, dfm, signal, drc)
- `engineering_findings.json` — tất cả findings
- `recommendations.json`
- `pcb_review_summary.json`
- `kicad_drc_report.json`
- `pcb_review_report.html`

---

## 3. Track Sizing Integration Points

### 3.1 Module hiện tại

`src/phase1/pcb/track_sizing.py` (M18):
- `width_for_current(current, rise_c, copper_oz, layer, standard)` — IPC-2221B
- `track_capacity_a(width, rise_c, copper_oz, layer)`
- `via_capacity_a(drill, rise_c, plating)`
- `via_drill_for_current(current, rise_c, plating)`
- `voltage_spacing_mm(voltage, coating)` — bảng 6-1
- `check_routing_rules(tracks, vias, net_currents, net_min_widths, net_voltages, net_clearances, matched_length_nets, board_min_width_mm, min_via_drill_mm, rise_c, copper_oz, standard)` → `list[RoutingRuleResult]`
- `summarize(results)` → dict

`RoutingRuleResult`: `rule_id`, `status`, `subject`, `message`, `evidence`

### 3.2 Điểm tích hợp vào M13

**Vị trí:** `run_pcb_review()` trong `pcb/review/engine.py`

**Cách tích hợp:**
1. Thêm module mới `pcb/review/track_sizing_review.py` với `run_track_sizing_review(model, collector, net_currents, copper_oz, ...)`
2. Chuyển `PCBTrack` → `TrackInfo`, `PCBVia` → `ViaInfo`
3. Gọi `check_routing_rules()` với dữ liệu từ model
4. Chuyển `RoutingRuleResult` → `PCBFinding` với category `CAT_POWER` hoặc category mới
5. Thêm vào `REVIEW_MODULES` list

**Dữ liệu cần:**
- `net_currents` — hiện có trong `run_pcb_review()` signature nhưng **chưa được truyền từ CLI**
- `copper_oz` — **chưa có** trong model, cần đọc từ stackup hoặc config
- `net_voltages` — **chưa có**
- `net_clearances` — có thể tính từ model
- `board_min_width_mm` — có trong `model.design_settings.min_track_width_mm`
- `min_via_drill_mm` — có trong `model.design_settings.min_via_drill_mm`

### 3.3 Copper thickness — phát hiện quan trọng

**Vấn đề:** Copper thickness không lưu trong `PCBAnalysisModel`. pcbnew API `GetStackupDescriptor()` trả về `SwigPyObject` không đọc được qua Python binding.

**Giải pháp khả thi:**
1. **Parse S-expression** trực tiếp từ file `.kicad_pcb` — stackup section có `(layer "F.Cu" (thickness 0.035))`
2. **Config file** — thêm `copper_oz` vào config YAML
3. **CLI option** — `--copper-oz 2oz`

**Bằng chứng:**
- `demo_projects/ecc83/unrouted_board.kicad_pcb` **có** stackup section với `(thickness 0.035)` = 1 oz
- `tests/demo_circuits/power_module.kicad_pcb` **không có** stackup (pcbnew không ghi khi tạo board mới)

**Kết luận:** Cần parse S-expression làm fallback, và config/CLI làm nguồn chính.

---

## 4. Pyflakes Breakdown thực tế

### 4.1 Tổng quan

| Nhóm | Số lượng |
|---|---|
| `src/` | 92 |
| `tests/` | 57 |
| **Tổng** | **149** |

### 4.2 Phân loại

| Loại | src/ | tests/ | Tổng |
|---|---|---|---|
| Import thừa | 68 | 53 | 121 |
| Biến gán nhưng không dùng | 24 | 4 | 28 |

### 4.3 Top file có nhiều warning nhất

| File | Số warning |
|---|---|
| `understanding/topology.py` | 10 |
| `pcb/autolayout/engine.py` | 7 |
| `review/power.py` | 6 |
| `review/thermal.py` | 5 |
| `review/signal.py` | 5 |
| `pcb/autolayout/export.py` | 4 |
| `review/protection.py` | 4 |
| `review/electrical.py` | 4 |

### 4.4 Phân loại theo nguyên nhân

**Import thừa trong `src/`:**
- Constants từ `review/findings.py` (CRITICAL, HIGH, LOW, MEDIUM, OPEN, STATUS_INFO, NEEDS_REVIEW)
- Helper functions từ `circuit/helpers.py` (is_resistor, is_adc, is_transceiver, ...)
- Dataclass utilities (`asdict`, `is_dataclass`, `field`)
- GUI imports (Qt, QWidget, QLabel)

**Biến thừa trong `src/`:**
- `ground_nets`, `power_nets` — tính toán nhưng không dùng trong review modules
- `by_ref`, `evidence`, `names`, `rects`, `offsets` — biến trung gian

**Import thừa trong `tests/`:**
- Nhiều import từ `phase1.pcb.review` và `phase1.pcb.autolayout` không dùng
- `json`, `shutil`, `tempfile`, `subprocess` trong test files

---

## 5. Baseline Test Results

**Command:** `python -m pytest -q --no-header`

**Kết quả:** **870 passed in 407.92s (0:06:47)**

**Xác nhận:** Baseline khớp với báo cáo trước (870 tests). Không có test fail, không có test skip bất thường.

---

## 6. Danh sách file cần sửa cho M21

### M21.1 — Track Sizing Integration

| File | Thay đổi |
|---|---|
| `src/phase1/pcb/review/track_sizing_review.py` | **MỚI** — adapter từ track_sizing → PCBFinding |
| `src/phase1/pcb/review/engine.py` | Thêm module vào REVIEW_MODULES, truyền tham số |
| `src/phase1/pcb/review/data_analyzer.py` | Thêm `copper_oz` vào model (parse S-expression) |
| `src/phase1/pcb/review/__init__.py` | Export module mới |
| `src/phase1/cli.py` | Thêm `--copper-oz` option cho pcb-review |
| `src/phase1/orchestration/runner.py` | Truyền copper_oz từ options |
| `tests/test_m21_track_sizing_integration.py` | **MỚI** — integration tests |

### M21.2 — Acceptance Checklist

| File | Thay đổi |
|---|---|
| `docs/reports/PHASE1_ACCEPTANCE.md` | Cập nhật M01 (evidence từ M20), M05 (deferred) |

### M21.3 — Pyflakes Cleanup

| Nhóm | File |
|---|---|
| src/ imports | ~30 file |
| src/ variables | ~15 file |
| tests/ imports | ~20 file |
| tests/ variables | ~4 file |

### M21.4 — Regression

| File | Thay đổi |
|---|---|
| `docs/reports/M21_TEST_REPORT.md` | **MỚI** |
| `docs/reports/M21_COMPLETION_REPORT.md` | **MỚI** |

---

## 7. Rủi ro tương thích

| Rủi ro | Mức độ | Giảm thiểu |
|---|---|---|
| Thay đổi `run_pcb_review()` signature | Thấp | Thêm tham số optional với default |
| Thay đổi `PCBAnalysisModel` | Thấp | Thêm field với default |
| Thay đổi report schema | Trung bình | Thêm category mới, không xóa cũ |
| Track sizing findings trùng với power review | Trung bình | Dedupe bằng rule_id khác nhau |
| Copper thickness không có trong board | Cao | Parse S-expression + config fallback |
| Pyflakes cleanup làm hỏng behavior | Thấp | Chạy test sau mỗi nhóm |

---

## 8. Kế hoạch triển khai M21

### Thứ tự

1. **M21.1a** — Đọc copper thickness từ S-expression (data_analyzer)
2. **M21.1b** — Tạo `track_sizing_review.py` adapter
3. **M21.1c** — Tích hợp vào `engine.py` + CLI option
4. **M21.1d** — Viết integration tests
5. **M21.2** — Cập nhật acceptance checklist
6. **M21.3** — Pyflakes cleanup theo nhóm (src imports → src vars → tests)
7. **M21.4** — Full regression + báo cáo

### Nguyên tắc

- Không thay đổi công thức IPC-2221B (41 tests hiện có bảo vệ)
- Không hard-code tên board
- Thiếu dữ liệu → NOT_VERIFIED, không PASS giả
- Chạy test sau mỗi bước
- Không commit cho đến khi được yêu cầu

---

## 9. Câu hỏi cần xác nhận trước khi triển khai

1. **Copper thickness:** Dùng config YAML, CLI option, hay parse S-expression? (Đề xuất: cả 3, ưu tiên S-expression → config → CLI)
2. **Category cho track sizing findings:** Dùng `CAT_POWER` hiện có hay tạo `CAT_TRACK_SIZING` mới?
3. **Rule ID prefix:** Dùng `RT-001..RT-006` hiện có hay prefix mới `TS-001..`?
4. **net_currents từ đâu:** M21 chỉ dùng dữ liệu có sẵn (từ CLI `--net-currents`), hay cần thêm?
5. **Pyflakes:** Dọn tất cả 149 warning hay chỉ src/ (92)?

---

**Trạng thái:** Chờ xác nhận trước khi bắt đầu STEP 2 (M21.1 Implementation).
