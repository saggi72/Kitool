# M23 Baseline Audit — Advanced Routing Engine

**Ngày audit:** 2026-12-09  
**Milestone:** M23 — Advanced Routing Engine  
**Trạng thái:** STEP 1 hoàn thành (chỉ phân tích, chưa sửa code)

---

## 0. Git State

| Hạng mục | Trạng thái |
|---|---|
| Branch | `main` |
| Working tree | **Sạch** |
| Local vs remote | **Ahead 5 commits** (M21, M22, báo cáo) |
| Commit gần nhất | `47058fa` (local) |
| Pyflakes | 0 warnings |
| Tests collected | **1002** |

**M22 đã hoàn thành:** M22.1 User Override, M22.2 Automatic Net Class, M22.3 Datasheet Current — tất cả PASS.

---

## 1. Trả lời 10 câu hỏi audit

### Câu 1: A* router hiện được tổ chức thế nào?

**File:** `src/phase1/pcb/autorouting/pathfinding.py` (202 dòng)

**Thuật toán:** A* trên lưới đều (uniform grid), 8 hướng di chuyển.

| Thành phần | Chi tiết |
|---|---|
| Heuristic | Octile distance (admissible cho 8 hướng) |
| Chi phí | Straight 1.0, Diagonal 1.414, Via 8.0 |
| Layer transition | Qua via, kiểm tra `via_allowed` callback |
| Deterministic | Có — heap với (priority, cost, state) |
| Deadline | Có — dừng giữa expansions |
| Iteration limit | Có — scale theo grid size |

**Điểm mạnh:**
- Diagonal không cắt góc qua cell bị chặn
- Through-hole pad nhận path trên mọi layer (`start_layers`/`goal_layers`)
- Stale heap entries được skip

**Điểm yếu cho M23:**
- Không có pair-state (route 2 net đồng thời)
- Không có length-aware cost
- Không có meander support

### Câu 2: Router có hỗ trợ nhiều copper layers chưa?

**Có.** `RoutingGrid.layers: list[str]` — danh sách layer từ board. Layer change qua via với `_VIA_COST = 8.0`. Grid rebuild per net.

### Câu 3: Via model hiện có thể biểu diễn through, blind và buried via không?

**Một phần.** `RoutingVia` có `from_layer` và `to_layer`:

```python
@dataclass
class RoutingVia:
    net: str
    x_mm: float
    y_mm: float
    diameter_mm: float = 0.8
    drill_mm: float = 0.4
    from_layer: str = "F.Cu"
    to_layer: str = "B.Cu"
```

**Có thể biểu diễn:**
- Through via: F.Cu → B.Cu ✅
- Blind via: F.Cu → In1.Cu ✅ (nếu layer pair hợp lệ)
- Buried via: In1.Cu → In2.Cu ✅

**Thiếu:**
- Via type field (through/blind/buried/micro)
- Annular ring validation
- Layer pair validation theo fabrication capability

### Câu 4: Copper zone được phân tích bằng module nào?

**File:** `src/phase1/pcb/review/data_analyzer.py` — `PCBZone`

```python
@dataclass
class PCBZone:
    net: str
    layer: str
    filled: bool = False
    priority: int = 0
```

**Extraction:** `pcbnew_bridge.py` line 180-186:
```python
for zone in board.Zones():
    result["zones"].append({
        "net": str(zone.GetNetname()),
        "layer": standard_layer(board, zone.GetLayer()),
        "filled": bool(zone.IsFilled()),
        "priority": int(zone.GetAssignedPriority()),
    })
```

**Thiếu cho via stitching:**
- **Zone outline polygon** — không có geometry
- **Zone filled polygon** — không có geometry
- **Zone bounding box** — không có

**Đây là gap chính cho M23.1.** Cần extend bridge để extract zone outline points.

### Câu 5: Có thể xác định GND plane connectivity bằng dữ liệu hiện tại không?

**Một phần.** `connectivity.py` xử lý zone đơn giản:

```python
zone_covered = net.name in filled_zones
if zone_covered:
    report.islands[net.name] = 1
    continue
```

**Nghĩa là:** một filled zone trên net → coi như net đã connected hoàn toàn.

**Thiếu:**
- Zone polygon geometry → không biết pad nào thực sự nằm trong zone
- Zone-to-zone connectivity qua via
- Zone split/island detection

**Cần cho M23.1:** zone polygon + point-in-polygon check.

### Câu 6: KiCad API đang dùng có hỗ trợ differential pair metadata không?

**Có, qua NETCLASS:**

```python
nc.GetDiffPairWidth()      # 0.2 mm (default)
nc.GetDiffPairGap()        # 0.25 mm (default)
nc.GetDiffPairViaGap()     # via gap
nc.HasDiffPairWidth()      # có set không
```

**BOARD_DESIGN_SETTINGS:**
```python
ds.GetCurrentDiffPairWidth()
ds.GetCurrentDiffPairGap()
ds.m_DiffPairDimensionsList
ds.m_DiffPairMeanderSettings
```

**Không có board-level diff pair API** trong Python binding — không có `board.GetDiffPairs()`. Diff pair info chỉ ở netclass level.

**Kết luận:** Pair detection phải từ net name + user config, không từ KiCad metadata trực tiếp.

### Câu 7: Có thể đọc chiều dài thực tế của các net như thế nào?

**Có, 2 cách:**

1. **`PCBAnalysisModel.net_lengths()`** — tổng track length per net từ board thật
2. **`RoutingCandidate.length_mm`** — tổng segment length từ routing result

**Thiếu:**
- Via contribution (via length = board thickness)
- Pad contribution
- Arc length (chỉ straight segments)
- Electrical delay (cần stackup + Dk)

### Câu 8: Có thể xuất paired tracks bằng API hiện tại không?

**Có.** `apply_routing()` trong `kicad_adapter.py` ghi segments/vias qua pcbnew script:

```python
track = pcbnew.PCB_TRACK(board)
track.SetStart(...)
track.SetEnd(...)
track.SetWidth(...)
track.SetLayer(...)
track.SetNet(net)
board.Add(track)
```

**Paired tracks = 2 tracks riêng biệt** với net khác nhau. Không cần API đặc biệt.

**Thiếu:**
- Không set diff pair flag (KiCad tự detect từ net name)
- Không có meander track generation

### Câu 9: M22 đã cung cấp đủ net constraints và electrical metadata chưa?

**Có.** M22 cung cấp:

| Module | Cung cấp |
|---|---|
| `pcb/net_class.py` | `NetClassSpec` với current, calculated/design width, clearance, via |
| `knowledge/current.py` | `CurrentEvidence` → `design_currents()` |
| `blocks/override.py` | User override cho block assignment |

**Đủ cho M23:** net class width/gap/clearance, current-aware sizing.

### Câu 10: Những module nào cần mở rộng và những module nào cần tạo mới?

**Mở rộng:**

| Module | Thay đổi |
|---|---|
| `pcbnew_bridge.py` | Extract zone outline polygon points |
| `review/data_analyzer.py` | `PCBZone` thêm `outline_points`, `bbox` |
| `autorouting/models.py` | `RoutingVia` thêm `via_type`, `annular_ring` |
| `autorouting/connectivity.py` | Zone polygon-based connectivity |

**Tạo mới:**

| Module | Chức năng |
|---|---|
| `autorouting/via_stitching.py` | M23.1 Via Stitching Engine |
| `autorouting/diff_pair.py` | M23.2 Differential Pair Engine |

---

## 2. Kiến trúc hiện tại — Tóm tắt

### 2.1 Module autorouting

| File | Dòng | Chức năng |
|---|---|---|
| `models.py` | 305 | RoutingLayer, Pad, Net, Obstacle, Segment, Via, Candidate, Result |
| `constraints.py` | ~150 | Obstacle kinds, constraint kinds, ConstraintSet |
| `grid.py` | 164 | RoutingGrid, build_grid với obstacle inflation |
| `pathfinding.py` | 202 | A* octile, layer transitions, deadline |
| `connectivity.py` | 240 | Union-find geometric connectivity |
| `priority.py` | ~100 | Net priority scoring |
| `track_gen.py` | ~150 | Track/via geometry generation |
| `engine.py` | 624 | route_nets, run_routing orchestration |
| `kicad_adapter.py` | ~190 | apply_routing qua pcbnew |
| `drc.py` | ~200 | validate_routing với KiCad DRC |
| `report.py` | ~200 | 7-file routing report |

### 2.2 Data flow hiện tại

```
PCB file
  → analyze_pcb() → PCBAnalysisModel
  → build_nets() → RoutingNet[]
  → build_obstacles() → RoutingObstacle[]
  → build_grid() per net → RoutingGrid
  → find_path() → PathResult
  → generate_tracks() → RoutingSegment[], RoutingVia[]
  → apply_routing() → routed PCB
  → validate_routing() → DRC
```

---

## 3. Gap analysis cho M23

### 3.1 M23.1 Via Stitching — Gaps

| Gap | Mức độ | Giải pháp |
|---|---|---|
| Zone outline polygon | **Cao** | Extend bridge: `zone.Outline().CPolyLine()` |
| Zone filled polygon | Trung bình | `zone.GetFilledPolysList()` |
| Point-in-polygon | Trung bình | Tạo geometry helper |
| Via-to-via clearance | Thấp | Đã có trong obstacles |
| GND net detection | Thấp | Đã có `is_ground_net()` |
| Via stitching strategies | Cao | Tạo mới: perimeter, grid |
| Connectivity validation sau refill | Trung bình | Dùng DRC unconnected items |

### 3.2 M23.2 Differential Pair — Gaps

| Gap | Mức độ | Giải pháp |
|---|---|---|
| Pair detection | Trung bình | Net name + user config |
| Pair-state A* | **Cao** | Tạo mới: joint path search |
| Length measurement | Thấp | Đã có `length_mm` |
| Skew calculation | Thấp | Tạo mới: đơn giản |
| Meander generation | Cao | Tạo mới: meander track gen |
| Diff pair width/gap | Thấp | Đã có trong NETCLASS |
| Paired track export | Thấp | Đã có `apply_routing` |

---

## 4. Đề xuất cấu trúc module M23

Theo convention hiện tại (flat modules trong `autorouting/`):

```
src/phase1/pcb/autorouting/
├── models.py              (mở rộng: ViaType, DiffPair models)
├── via_stitching.py       (MỚI — M23.1)
├── diff_pair.py           (MỚI — M23.2)
└── geometry.py            (MỚI — point-in-polygon, polygon helpers)
```

**Lý do flat:** nhất quán với 11 module hiện có trong `autorouting/`.

---

## 5. Data model đề xuất

### 5.1 Via Stitching (M23.1)

```python
@dataclass
class ViaStitchCandidate:
    x_mm: float
    y_mm: float
    net: str
    from_layer: str
    to_layer: str
    diameter_mm: float
    drill_mm: float
    strategy: str          # perimeter, grid, local
    status: str            # VALID, REJECTED
    rejection_reason: str = ""
    clearance_mm: float = 0.0

@dataclass
class ViaStitchPlan:
    candidates: list[ViaStitchCandidate]
    accepted: list[ViaStitchCandidate]
    rejected: list[ViaStitchCandidate]
    zone_count: int
    layer_pairs: list[tuple[str, str]]
    status: str
```

### 5.2 Differential Pair (M23.2)

```python
@dataclass
class DiffPair:
    pair_id: str
    positive_net: str
    negative_net: str
    interface: str         # CAN, USB, ETHERNET, LVDS
    width_mm: float
    gap_mm: float
    max_skew_mm: float
    status: str            # CONFIRMED, NEEDS_REVIEW
    evidence: list[str]

@dataclass
class DiffPairResult:
    pair: DiffPair
    positive_candidate: RoutingCandidate
    negative_candidate: RoutingCandidate
    positive_length_mm: float
    negative_length_mm: float
    skew_mm: float
    status: str            # ROUTED, INFEASIBLE, SKEW_EXCEEDED
```

---

## 6. Thứ tự triển khai

### STEP 2 — Geometry foundation

1. Tạo `autorouting/geometry.py` — point-in-polygon, polygon bbox, distance
2. Extend `pcbnew_bridge.py` — zone outline extraction
3. Extend `data_analyzer.py` — `PCBZone.outline_points`

### STEP 3 — M23.1 Via Stitching

1. Tạo `autorouting/via_stitching.py`
2. Ground zone detection
3. Candidate generation (perimeter, grid)
4. Geometry validation
5. Connectivity validation
6. KiCad export (reuse `apply_routing`)
7. Tests

### STEP 4 — M23.2 Differential Pair

1. Tạo `autorouting/diff_pair.py`
2. Pair detection
3. Joint routing (P route, N route với offset)
4. Length measurement + skew
5. Tests

### STEP 5 — Integration

1. CLI commands: `phase1 stitch`, `phase1 diffpair`
2. Pipeline integration
3. End-to-end test

### STEP 6 — Regression & Reports

1. Full test suite
2. PCB regression 3 boards
3. Reports

---

## 7. Rủi ro

| Rủi ro | Mức độ | Giảm thiểu |
|---|---|---|
| Zone polygon extraction phức tạp | Cao | Fallback: zone bbox nếu outline fail |
| Pair-state A* phức tạp | Cao | Simplified: route P trước, N với offset constraint |
| Meander generation | Trung bình | Defer nếu quá phức tạp, báo SKEW_EXCEEDED |
| DRC regression | Trung bình | Chạy DRC sau mỗi export |
| Performance | Thấp | Via stitching là post-processing |

---

## 8. Câu hỏi cần xác nhận

1. **Zone polygon:** Extend bridge để extract outline — OK?
2. **Via stitching strategies:** Perimeter + Grid trước, Local sau — OK?
3. **Diff pair routing:** Simplified (route P, N với offset) hay full pair-state A*?
4. **Meander:** Có cần trong M23 hay defer M24?
5. **CLI naming:** `phase1 stitch`, `phase1 diffpair` — OK?

---

**Trạng thái:** Chờ xác nhận trước STEP 2.
