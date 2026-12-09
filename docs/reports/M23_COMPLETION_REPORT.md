# M23 — Advanced Routing Engine

**Ngày:** 2026-12-09  
**Trạng thái:** Hoàn thành

---

## 1. Tổng quan

M23 bổ sung hai engine routing nâng cao trên nền A* router hiện có:

| Work package | Module | Chức năng |
|---|---|---|
| M23.1 | `via_stitching.py` | Via stitching cho ground plane |
| M23.2 | `diff_pair.py` | Differential pair routing với length matching |
| Foundation | `geometry.py` | Point-in-polygon, polygon helpers |

---

## 2. M23.1 — Via Stitching Engine

### 2.1 Chức năng

Tự động đề xuất via kết nối ground copper giữa nhiều layer.

**Strategies:**
- `perimeter` — via dọc theo biên zone, inset vào trong
- `grid` — via theo lưới trong zone

**Validation (mỗi candidate):**
| Check | Rejection reason |
|---|---|
| Center trong zone, inset đủ | `OUTSIDE_ZONE`, `ZONE_EDGE_CLEARANCE` |
| Không chạm copper net khác | `OTHER_NET_CLEARANCE` |
| Không chạm keepout | `KEEPOUT` |
| Trong board edge clearance | `BOARD_EDGE_CLEARANCE` |
| Không trùng via khác | `DUPLICATE_VIA` |

### 2.2 Zone polygon extraction

**Vấn đề:** `PCBZone` chỉ có `filled: bool`, không có geometry.

**Giải pháp:** Extend `pcbnew_bridge.py` để extract zone outline:

```python
outline = zone.Outline()
for outline_index in range(outline.OutlineCount()):
    chain = outline.COutline(outline_index)
    points = []
    for vertex_index in range(chain.PointCount()):
        vertex = chain.CPoint(vertex_index)
        points.append([mm(vertex.x), mm(vertex.y)])
```

**Kết quả:** `PCBZone.outline_points: list[list[list[float]]]` + `bbox`.

### 2.3 Kết quả thực tế

**stickhub (KiCad demo, 2 GND zones F.Cu + B.Cu):**
```bash
phase1 stitch StickHub.kicad_sch --pcb StickHub.kicad_pcb --net GND --spacing 8.0
```

| Metric | Giá trị |
|---|---|
| Zones | 2 (F.Cu, B.Cu) |
| Layer pairs | B.Cu → F.Cu |
| Candidates | 18 |
| Accepted | **10 vias** |
| Rejected | 8 (ZONE_EDGE_CLEARANCE) |

**ecc83 (1 GND zone B.Cu):**
- Status: `NOT_APPLICABLE` — cần ít nhất 2 layer

---

## 3. M23.2 — Differential Pair Engine

### 3.1 Chức năng

Route cặp vi sai như một unit với coupled search.

**Pair detection:**
| Method | Status |
|---|---|
| Net name (`CANH`/`CANL`, `USB_DP`/`USB_DM`, `_P`/`_N`) | `NEEDS_REVIEW` |
| User confirm | `CONFIRMED` |

**Interface detection:** CAN, USB, ETHERNET, LVDS, UNKNOWN

### 3.2 Coupled routing

```
1. Route positive net (A*)
2. Block positive path + gap trong grid
3. Route negative net trên grid đã block
4. Đo length, tính skew
5. Nếu skew > max: thêm meander vào net ngắn hơn
```

**Điểm quan trọng:** Negative net bị constrain bởi positive path — không route độc lập.

### 3.3 Length matching

| Metric | Công thức |
|---|---|
| Positive length | Tổng segment length |
| Negative length | Tổng segment length |
| Skew | `abs(L_pos - L_neg)` |
| Meander | Square wave, `2 × amplitude` mỗi tooth |

**Meander chỉ thêm khi:**
- Skew > max_skew
- Segment đủ dài (≥ 2 × pitch)
- Không gây vi phạm geometry

### 3.4 Kết quả

| Status | Ý nghĩa |
|---|---|
| `ROUTED` | Cả 2 net route, skew trong limit |
| `INFEASIBLE` | Không route được |
| `SKEW_EXCEEDED` | Route được nhưng skew vượt limit |

---

## 4. Geometry Foundation

**File:** `autorouting/geometry.py`

| Function | Chức năng |
|---|---|
| `point_in_polygon()` | Ray casting, on-edge = inside |
| `point_polygon_edge_distance()` | Khoảng cách tới biên |
| `circle_inside_polygon()` | Circle fit trong polygon |
| `circle_clear_of_polygon()` | Circle không chạm polygon |
| `perimeter_points()` | Points dọc biên với spacing |
| `grid_points()` | Points theo lưới trong bbox |
| `polygon_area()` | Shoelace formula |

---

## 5. CLI Commands

```bash
# Via stitching
phase1 stitch <schematic> --pcb <board> --net GND --spacing 8.0 --output build

# Differential pair detection
phase1 diffpair <schematic> --output build
```

---

## 6. Tests — 60 tests

| Nhóm | Số test |
|---|---|
| Geometry | 19 |
| Via stitching | 16 |
| Diff pair | 25 |

**Kết quả:** 60 passed

---

## 7. Backward compatibility

| Hạng mục | Trạng thái |
|---|---|
| A* router | Không đổi |
| `PCBZone` | Field mới có default |
| `pcbnew_bridge` | Thêm zone outline, không phá cũ |
| Pipeline | Không đổi |
| CLI cũ | Không đổi |

---

## 8. Hạn chế

| Hạn chế | Ghi chú |
|---|---|
| Via stitching chưa export sang KiCad | Chỉ generate plan |
| Diff pair chưa export sang KiCad | Chỉ route + measure |
| Meander đơn giản | Square wave, chưa tối ưu |
| Chưa có pair-state A* đầy đủ | Coupled search qua grid blocking |
| Chưa có impedance control | Thuộc M24 |
| Chưa có benchmark với A* | Cần board có diff pair thật |
