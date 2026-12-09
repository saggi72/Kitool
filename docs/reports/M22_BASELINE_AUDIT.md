# M22 Baseline Audit — Circuit Intelligence Enhancement

**Ngày audit:** 2026-12-09  
**Milestone:** M22 — Circuit Intelligence Enhancement  
**Trạng thái:** STEP 1 hoàn thành (chỉ phân tích, chưa sửa code)

---

## 0. Git State — Kiểm tra trước khi bắt đầu

| Hạng mục | Trạng thái |
|---|---|
| Branch | `main` |
| Working tree | **Sạch** |
| Local vs remote | **Ahead 3 commits** — M21 + 2 báo cáo chưa push |
| Commit M21 | `3860119` (local) |
| Remote main | `879f8f7` |
| Pyflakes | 0 warnings |
| Tests collected | 897 |

**⚠️ Lưu ý:** 3 commit chưa push (`3860119`, `57b7333`, `b489975`). Push trước đó thất bại với 403 Forbidden (credential hết hạn). **Cần quyết định của người dùng trước khi tiếp tục M22** — không tự ý bỏ qua commit nền tảng.

---

## 1. Trả lời 8 câu hỏi audit

### Câu 1: M05 hiện phân loại functional block bằng thuật toán nào?

**File:** `src/phase1/blocks/classifier.py` (93 dòng)

**Thuật toán:** Rule-based role mapping, không phải AI hay graph inference.

```
Component → M03 topology analysis → roles[]
  → config.role_map[role] → block_id
  → primary_role = first role in _PRIMARY_ROLE_ORDER
  → primary_block = role_map[primary_role]
  → secondary_blocks = other mapped blocks
  → status = SUGGESTED hoặc NEEDS_REVIEW
```

**Điểm quan trọng:**
- `_PRIMARY_ROLE_ORDER` (23 role) quyết định primary block
- `BlockConfig.role_map` từ `block_hierarchy.yaml` map role → block
- Không có graph inference, không có AI classification trong M05
- Component không có role → `NEEDS_REVIEW`
- **Không có cơ chế user override** — đây là gap chính cho M22.1

**Pipeline stage:** `_stage_blocks()` trong `runner.py:278` gọi `classify_blocks()` → `build_hierarchy()`.

### Câu 2: Có thể tích hợp user override vào đâu mà không phá assignment pipeline?

**Điểm tích hợp:** Sau `classify_blocks()`, trước `build_hierarchy()`.

```
_stage_blocks(ctx):
    assignments = classify_blocks(components, topology, config)   # automatic
    assignments = apply_user_overrides(assignments, overrides)    # MỚI — M22.1
    return build_hierarchy(components, nets, assignments, config)
```

**Lý do chọn điểm này:**
- `BlockAssignment` là dataclass đơn giản, dễ mở rộng field
- `build_hierarchy()` chỉ đọc assignments, không quan tâm nguồn gốc
- Không phá automatic classification — override chỉ thay thế kết quả
- Downstream (graph, consistency, review) nhận assignments đã override

**Không nên tích hợp:**
- Trong `classify_blocks()` — trộn logic automatic với user input
- Trong `build_hierarchy()` — quá muộn, mất thông tin assignment gốc

### Câu 3: `generate_pcbs.py` hiện tạo net class theo cách nào?

**File:** `tests/demo_circuits/generate_pcbs.py`

**Cách hiện tại:** Hard-code + name matching.

```python
NET_CLASSES = {
    "Power": {"track_width_mm": 0.8, "clearance_mm": 0.3, ...},
    "Signal": {"track_width_mm": 0.25, "clearance_mm": 0.2, ...},
}

POWER_NET_HINTS = ("GND", "VIN", "SW", "+5V", "VCC", "VDD")

def net_class_for(net_name):
    return "Power" if any(hint in net_name.upper() for hint in POWER_NET_HINTS) else "Signal"
```

**Vấn đề:**
- Chỉ phân loại bằng tên net — không dùng connectivity, pin function, topology
- Width hard-code — không tính theo dòng điện thực tế
- Không có margin configurable
- Không có preview/validation
- Ghi trực tiếp vào `.kicad_pro` — không có assisted apply

**Đây là gap chính cho M22.2.**

### Câu 4: Track sizing engine nhận dữ liệu current từ đâu?

**Hiện tại:** Chỉ từ CLI `--net-currents` (JSON file do người dùng cung cấp).

**Luồng:**
```
CLI --net-currents currents.json
  → _cmd_pcb_review() đọc JSON → dict[str, float]
  → AnalysisOptions.pcb_net_currents
  → run_pcb_review(net_currents=...)
  → run_track_sizing_review(net_currents=...)
  → check_routing_rules(net_currents=...)
```

**Không có:**
- Tự động suy ra từ datasheet
- Tự động suy ra từ component knowledge
- Tự động suy ra từ topology

**Đây là gap chính cho M22.3.**

### Câu 5: Datasheet parser hoặc PDF extraction module nào có thể tái sử dụng?

**Có sẵn:**

| Module | Chức năng | Tái sử dụng |
|---|---|---|
| `knowledge/datasheet.py` | Load component database YAML/JSON, `extract_pdf_text()` | ✅ |
| `knowledge/component.py` | `ComponentKnowledge`, `Parameter` với provenance | ✅ |
| `knowledge/evidence.py` | `EvidenceStore`, `EvidenceRecord` với provenance levels | ✅ |
| `config/component_database.yaml` | Schema mẫu cho datasheet data | ✅ |

**`extract_pdf_text()`:** Dùng `pypdf` nếu có, trả `""` nếu không. **pypdf chưa cài trong venv.**

**`ComponentKnowledge` đã có:**
- `absolute_maximum_ratings: list[Parameter]`
- `recommended_operating: list[Parameter]`
- `electrical_characteristics: list[Parameter]`
- `Parameter` có `value`, `unit`, `source`, `provenance`, `page`

**Đây là nền tảng tốt cho M22.3** — cần thêm:
- PDF table extraction
- Part number matching
- Confidence model
- User verification workflow

### Câu 6: Model nào cần mở rộng?

| Model | File | Mở rộng cho |
|---|---|---|
| `BlockAssignment` | `blocks/classifier.py` | Thêm `source`, `locked`, `user_note`, `override_status` |
| `BlockConfig` | `blocks/rules.py` | Thêm load/save user overrides |
| `ComponentKnowledge` | `knowledge/component.py` | Thêm `current_requirements` |
| `Parameter` | `knowledge/component.py` | Thêm `min_typ_max`, `operating_condition` |
| `NetClass` | `pcb/routing.py` | Thêm `current_a`, `width_source`, `margin` |
| `RoutingRequirement` | `pcb/routing.py` | Thêm `calculated_width`, `design_width`, `manufacturing_min` |
| `PCBAnalysisModel` | `pcb/review/data_analyzer.py` | Đã có `copper_thickness_mm` (M21) |

**Model mới cần tạo:**
- `UserOverride` — lưu override với audit trail
- `NetClassSpec` — net class được generate tự động
- `CurrentRequirement` — dòng điện với evidence
- `DatasheetEvidence` — extracted value với confidence

### Câu 7: Làm thế nào đảm bảo user-confirmed data không bị AI hoặc automatic process ghi đè?

**Nguyên tắc priority (từ cao xuống thấp):**

| Priority | Source | Ghi đè được bởi |
|---|---|---|
| 1 | User lock | Không ai |
| 2 | User override | Chỉ user |
| 3 | Datasheet verified | Không tự động |
| 4 | Rule-based | User, datasheet |
| 5 | Graph inference | User, datasheet, rule |
| 6 | AI assisted | Tất cả trên |
| 7 | Unknown | Tất cả trên |

**Cơ chế:**
- `EvidenceRecord.provenance` đã có 6 levels (M09)
- `USER_DEFINED` > `DATASHEET_VERIFIED` > `LIBRARY_DERIVED` > `RULE_INFERRED` > `AI_SUGGESTED` > `UNKNOWN`
- Override engine kiểm tra `locked` trước khi apply automatic
- AI review không bao giờ ghi đè `USER_DEFINED` (đã có trong M06/M10)

**Cần thêm:**
- `locked: bool` trong `BlockAssignment`
- `apply_user_overrides()` kiểm tra lock
- Audit trail trong override file

### Câu 8: Làm thế nào để toàn bộ workflow hoạt động end-to-end?

**Workflow mục tiêu:**

```
Schematic
  → M01 parse netlist
  → M03 topology analysis → roles
  → M05 classify_blocks → automatic assignments
  → M22.1 apply_user_overrides → final assignments (user lock preserved)
  → M05 build_hierarchy → functional blocks
  → M22.3 datasheet extraction → current requirements (evidence-backed)
  → M22.2 net class engine → net classes (current-aware)
  → M18 track_sizing → width validation
  → M13 PCB review → findings (TS-xxx)
  → KiCad export → .kicad_pro net classes
```

**Điểm tích hợp:**
1. `_stage_blocks()` — thêm `apply_user_overrides()`
2. `_stage_knowledge()` — thêm datasheet current extraction
3. `_stage_pcb_review()` — thêm net class generation
4. `generate_pcbs.py` — thay hard-code bằng engine

**Backward compatibility:**
- Nếu không có override file → workflow cũ chạy nguyên
- Nếu không có datasheet → NOT_VERIFIED như hiện tại
- Nếu không bật M22 → hard-code net class vẫn dùng được

---

## 2. Kiến trúc hiện tại — Tóm tắt

### 2.1 Module liên quan M22

| Module | File | Chức năng | Trạng thái |
|---|---|---|---|
| M05 Classifier | `blocks/classifier.py` | Role → block mapping | Hoạt động, không có override |
| M05 Rules | `blocks/rules.py` | Load block config YAML | Hoạt động |
| M05 Hierarchy | `blocks/hierarchy.py` | Build block records | Hoạt động |
| M09 Component | `knowledge/component.py` | ComponentKnowledge, Parameter | Hoạt động |
| M09 Datasheet | `knowledge/datasheet.py` | Load DB, extract PDF text | Hoạt động, pypdf chưa cài |
| M09 Evidence | `knowledge/evidence.py` | EvidenceStore, provenance | Hoạt động |
| M12 Routing | `pcb/routing.py` | classify_net, build_routing_requirements | Hoạt động, name-based |
| M18 Track Sizing | `pcb/track_sizing.py` | IPC-2221B, check_routing_rules | Hoạt động |
| M21 Track Review | `pcb/review/track_sizing_review.py` | Adapter → PCBFinding | Hoạt động |
| Demo Generator | `tests/demo_circuits/generate_pcbs.py` | Hard-code net class | Cần thay thế |

### 2.2 Data flow hiện tại

```
Netlist XML
  → Component[], Net[]
  → TopologyResult (roles, insights, relationships)
  → BlockAssignment[] (primary, secondary, evidence, confidence)
  → BlockRecord{} (components, nets, dependencies)
  → ComponentKnowledge[] (parameters, provenance)
  → NetClass[] (classification, priority)
  → RoutingRequirement[] (width, clearance — UNDEFINED nếu không có data)
  → PCBFinding[] (findings)
```

---

## 3. Chức năng còn thiếu

### 3.1 M22.1 — User Override

| Thiếu | Chi tiết |
|---|---|
| Override model | Không có `UserOverride` dataclass |
| Persistence | Không có file lưu override |
| Lock mechanism | Không có `locked` field |
| Conflict detection | Không có |
| Audit trail | Không có |
| CLI command | Không có `phase1 override` |
| Re-evaluation | Không có |

### 3.2 M22.2 — Automatic Net Class

| Thiếu | Chi tiết |
|---|---|
| Current-aware classification | Chỉ name-based |
| Width calculation | Hard-code, không tính từ current |
| Margin config | Không có |
| Preview/validation | Không có |
| KiCad export | Ghi trực tiếp, không assisted |
| Report | Không có |

### 3.3 M22.3 — Datasheet Current Intelligence

| Thiếu | Chi tiết |
|---|---|
| PDF table extraction | Chỉ có text extraction |
| Part number matching | Chỉ exact match |
| Confidence model | Chỉ có provenance level |
| User verification | Không có workflow |
| Current type distinction | Không phân biệt absolute/recommended/peak/continuous |
| Integration với M22.2 | Không có |

---

## 4. Đề xuất cấu trúc module M22

```
src/phase1/
├── blocks/
│   ├── classifier.py          (mở rộng: source, locked)
│   ├── override.py            (MỚI — M22.1)
│   └── rules.py               (mở rộng: load/save overrides)
├── knowledge/
│   ├── datasheet.py           (mở rộng: PDF table, part matching)
│   ├── current.py             (MỚI — M22.3)
│   └── component.py           (mở rộng: current_requirements)
├── pcb/
│   ├── net_class.py           (MỚI — M22.2)
│   ├── track_sizing.py        (không đổi — tái sử dụng)
│   └── routing.py             (mở rộng: current-aware)
└── config/
    └── net_class_rules.yaml   (MỚI — M22.2 config)
```

---

## 5. Data model đề xuất

### 5.1 UserOverride (M22.1)

```python
@dataclass
class UserOverride:
    reference: str
    original_block: str
    assigned_block: str
    source: str = "user_override"   # automatic, rule_based, user_override
    locked: bool = False
    user_note: str = ""
    timestamp: str = ""
    evidence: list[str] = field(default_factory=list)
    schema_version: int = 1
```

### 5.2 NetClassSpec (M22.2)

```python
@dataclass
class NetClassSpec:
    name: str
    nets: list[str]
    classification: str
    current_a: float | None = None
    copper_oz: str = "1oz"
    layer: str = "external"
    rise_c: float = 10.0
    calculated_width_mm: float | None = None
    design_width_mm: float | None = None
    manufacturing_min_mm: float | None = None
    margin: float = 1.2
    clearance_mm: float = 0.2
    source: str = "auto"
    status: str = "SUGGESTED"
```

### 5.3 CurrentRequirement (M22.3)

```python
@dataclass
class CurrentRequirement:
    reference: str
    part_number: str
    current_type: str   # absolute_max, recommended, peak, continuous, supply
    value_a: float
    unit: str = "A"
    operating_condition: str = ""
    min_typ_max: str = ""   # min, typ, max
    source_document: str = ""
    datasheet_revision: str = ""
    page: str = ""
    source_text: str = ""
    extraction_method: str = ""
    confidence: str = "UNVERIFIED"   # HIGH, MEDIUM, LOW, UNVERIFIED
    validation_status: str = "NOT_VERIFIED"
    user_confirmed: bool = False
```

---

## 6. API changes đề xuất

### 6.1 CLI mới

```bash
# M22.1 — User override
phase1 override <schematic> --assign U1=POWER_SUPPLY --lock U1
phase1 override <schematic> --exclude U1 --note "not a power supply"
phase1 override <schematic> --reset U1
phase1 override <schematic> --list

# M22.2 — Net class
phase1 netclass <schematic> --pcb <board> --preview
phase1 netclass <schematic> --pcb <board> --apply
phase1 netclass <schematic> --pcb <board> --report

# M22.3 — Datasheet
phase1 datasheet <schematic> --pdf <datasheet.pdf> --part MCP2551
phase1 datasheet <schematic> --verify --list
```

### 6.2 AnalysisOptions mở rộng

```python
@dataclass
class AnalysisOptions:
    ...
    override_path: Path | None = None        # M22.1
    enable_net_class: bool = False           # M22.2
    net_class_config: Path | None = None     # M22.2
    datasheet_dir: Path | None = None        # M22.3
    enable_datasheet: bool = False           # M22.3
```

---

## 7. Rủi ro phụ thuộc

| Rủi ro | Mức độ | Giảm thiểu |
|---|---|---|
| pypdf chưa cài | Trung bình | Optional dependency, fallback text extraction |
| PDF scan không có text layer | Trung bình | NOT_VERIFIED, không OCR trong M22 |
| Part number matching sai | Cao | Exact match + user confirmation |
| Override conflict với schematic update | Trung bình | Giữ override, báo conflict |
| Net class ghi đè user class | Cao | Preview mode mặc định |
| Performance pipeline | Thấp | Cache datasheet extraction |
| Backward compatibility | Trung bình | Feature flag, default off |

---

## 8. Thứ tự triển khai M22

### STEP 2 — M22.1 User Override

1. Tạo `blocks/override.py` — `UserOverride` model, load/save
2. Mở rộng `BlockAssignment` — thêm `source`, `locked`
3. Tạo `apply_user_overrides()` — áp dụng sau `classify_blocks()`
4. Tích hợp vào `_stage_blocks()`
5. CLI command `phase1 override`
6. Tests: 14 test theo yêu cầu
7. Cập nhật M05 acceptance → PASS

### STEP 3 — M22.2 Automatic Net Class

1. Tạo `pcb/net_class.py` — `NetClassSpec`, engine
2. Tạo `config/net_class_rules.yaml` — config
3. Tích hợp `track_sizing.width_for_current()` — không duplicate
4. Tạo `generate_net_classes()` — từ net + current + copper
5. CLI command `phase1 netclass`
6. Tích hợp vào `_stage_pcb_review()`
7. Thay hard-code trong `generate_pcbs.py`
8. Tests: 17 test theo yêu cầu

### STEP 4 — M22.3 Datasheet Current Intelligence

1. Mở rộng `knowledge/datasheet.py` — PDF table extraction
2. Tạo `knowledge/current.py` — `CurrentRequirement`, extraction
3. Part number matching — exact + alias + suffix
4. Confidence model — HIGH/MEDIUM/LOW/UNVERIFIED
5. User verification workflow
6. CLI command `phase1 datasheet`
7. Tích hợp với M22.2
8. Tests: 17 test theo yêu cầu

### STEP 5 — Integration

1. End-to-end workflow test
2. Schematic → Block → Override → Net Class → Track Sizing → PCB Review
3. Real datasheet test
4. Real schematic test

### STEP 6 — Regression & Completion

1. Full test suite
2. Pyflakes
3. PCB regression 3 boards
4. Completion report

---

## 9. Câu hỏi cần xác nhận trước khi triển khai

1. **Push M21 trước?** 3 commit chưa push (`3860119`, `57b7333`, `b489975`). Cần xác thực credential GitHub trước khi bắt đầu M22.
2. **pypdf dependency:** Cài `pypdf` vào venv? (Optional, fallback text extraction nếu không có)
3. **Override file format:** YAML (như config hiện tại) hay JSON?
4. **Net class config:** File riêng `net_class_rules.yaml` hay thêm vào `block_hierarchy.yaml`?
5. **Datasheet PDF mẫu:** Có datasheet PDF thật để test không? (Cần license rõ ràng)
6. **CLI command naming:** `override`, `netclass`, `datasheet` — OK không?

---

**Trạng thái:** Chờ xác nhận trước khi bắt đầu STEP 2 (M22.1 Implementation).
