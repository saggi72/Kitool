# Phase 1 — Circuit Intelligence Engine

## Báo cáo tổng hợp dự án

**Phiên bản:** 0.7.0
**Ngày:** 2026-12-06
**Môi trường:** Windows, Python 3.12.3 (venv), KiCad 10.0.7

---

## 1. Tổng quan

Engine phân tích mạch KiCad, từ netlist đến PCB: hiểu mạch, review thiết kế,
chuẩn bị layout, auto-layout, auto-routing và xuất PCB hoàn chỉnh. Mọi kết luận
đều có bằng chứng; hard constraint là điều kiện hợp lệ, không phải điểm trừ.

**Quy mô mã nguồn:**

| Hạng mục | Số lượng |
|---|---|
| File nguồn (`src/phase1`) | 175 |
| Dòng mã nguồn | 26,617 |
| File test | 38 |
| Dòng test | 6,166 |
| Test pass | 705 |
| Milestone hoàn thành | M01–M15 |
| CLI command | 13 |
| GUI tab | 13 |

---

## 2. Kiến trúc theo milestone

| Milestone | Nội dung |
|---|---|
| M01 | Xuất netlist KiCad, parse XML, trạng thái pin (CONNECTED/UNCONNECTED/UNKNOWN) |
| M02 | Pin Logic YAML, đối chiếu với netlist thực |
| M03 | Phân tích topology mạch: nguồn, MCU, truyền thông, cảm biến, driver |
| M04 | Đồ thị kết nối đa loại: component, pin, net, block |
| M05 | Gợi ý block chức năng theo hierarchy cấu hình được |
| M06 | Phân tích AI cục bộ (Ollama, LM Studio, OpenAI-compatible) |
| M07 | Validate, giải quyết xung đột, báo cáo có manifest đầy đủ |
| M08 | Pipeline thống nhất, CLI 6 lệnh, output có cấu trúc |
| M09 | Hiểu mạch và knowledge base: 39 topology matcher, rule engine |
| M10 | AI design review: electrical, power, signal, protection, thermal, DFM, DFT |
| M11 | GUI PyQt6: 13 tab, project explorer, review dashboard |
| M12 | PCB layout preparation: pcbnew bridge, footprint model, zone, constraint |
| M13 | PCB design rule & layout review: DRC, connectivity, placement, DFM, SI |
| M14 | PCB auto-layout: role, topology, group, zone, simulated annealing, board growth |
| M15 | PCB auto-routing: connectivity, constraint, priority, grid, A*, track/via, DRC |

---

## 3. Kết quả chạy trên 5 board demo KiCad

Mỗi board được strip track (giữ footprint, zone, net, outline), sau đó chạy
routing trên bản copy. File gốc không bị sửa.

| Board | Loại mạch | Board (mm) | Nets | Routed | Completion | DRC | Lỗi error |
|---|---|---|---|---|---|---|---|
| ecc83 | Tube analog | 52×46 | 8 | 7 | 87.5% | WARNING | 0 |
| pic_programmer | MCU digital (PIC) | 160×99 | 33 | 28 | 84.9% | FAIL | 5 |
| interf_u | Interface 2 lớp | 116×108 | 70 | 32 | 45.7% | FAIL | 1 |
| sonde_xilinx | Probe/measurement | 81×43 | 25 | 10 | 40.0% | FAIL | 3 |
| stickhub | USB hub | 16.6×40.1 | 42 | 0 | 0% | NOT_RUN | — |

**Chi tiết lỗi DRC mới:**

| Board | Loại lỗi |
|---|---|
| ecc83 | 8 hole_to_hole (warning) |
| pic_programmer | 3 clearance (error), 2 starved_thermal (error), 1 track_dangling, 18 hole_to_hole |
| interf_u | 1 starved_thermal (error), 32 hole_to_hole, 1 holes_co_located |
| sonde_xilinx | 1 shorting_items (error), 2 starved_thermal (error), 1 track_dangling, 14 hole_to_hole |
| stickhub | Không route được: board 16.6×40.1mm với 94 footprints |

**File PCB xuất ra:**

```
demo_projects/
├── ecc83/
│   ├── unrouted_board.kicad_pcb
│   └── route/routed_board.kicad_pcb          ← PCB hoàn chỉnh
├── interf_u/route/routed_board.kicad_pcb
├── pic_programmer/route/routed_board.kicad_pcb
├── sonde_xilinx/route/routed_board.kicad_pcb
└── stickhub/route/                            (không có PCB: 0 net routed)
```

---

## 4. Các bug thật đã tìm và sửa trong quá trình test

| # | Bug | Ảnh hưởng | Cách sửa |
|---|---|---|---|
| 1 | DRC không deterministic ở mức cặp item | Báo lỗi giả | So sánh theo UUID item, fallback type+count |
| 2 | Track cắt nhau giữa các net | Short | Rebuild grid theo từng net, thêm track mới vào obstacle |
| 3 | Track chạm mép board | Edge clearance | Edge keepout theo outline thật + vùng ngoài |
| 4 | Grid không bao phủ pads | Path fail | Mở rộng grid theo pad bbox |
| 5 | WinError 206 (command line quá dài) | Export fail | Payload qua file tạm |
| 6 | Zone GND bị track cắt | Clearance | Refill zone sau khi thêm copper |
| 7 | Track không chạm pad | Dangling | Elbow 45° giữ nguyên endpoint |
| 8 | Pad dùng GetSize thay vì bbox thật | Clearance | Dùng bounding box copper thật |
| 9 | Connector đặt ngoài board | Hard violation | Trả về tâm footprint, hoán đổi courtyard khi xoay 90° |
| 10 | Export chỉ chạy khi bật feedback | Không có PCB | Export độc lập với feedback |
| 11 | Shelf packing zip sai thứ tự | 15 overlap | Map offset theo reference |
| 12 | Count-based DRC che lỗi thật | False PASS | UUID matching |
| 13 | Grid không bù diagonal move | Clearance | Inflate thêm nửa grid step |
| 14 | Courtyard bị xoay 2 lần | Overlap ẩn | Bridge trả local size |
| 15 | Courtyard không centered tại origin | Overlap ẩn | Bridge trả offset local, xoay cùng footprint |
| 16 | Placement đặt trùng vị trí | Overlap | Kiểm tra cả placement đã đặt trong cùng run |

---

## 5. Tính năng mới theo yêu cầu

### Layout quality gate (`layout_check.py`)

Đo và quyết định layout có được route hay không:

| Chỉ số | Ý nghĩa |
|---|---|
| `fill_ratio` | Diện tích courtyard / diện tích board |
| `spread_ratio` | Khoảng cách trung bình từ tâm board / đường chéo |
| `overlap_count` | Số cặp courtyard chồng lấn |
| `outside_count` | Số courtyard ra ngoài board |
| `estimated_routing_mm` | Chiều dài Manhattan giữa các pad liên tiếp |

Layout có overlap hoặc ra ngoài board là **FAIL** và không được export.

### Board growth (`board_growth.py`)

Khi layout không hợp lệ trên outline cho trước, board mở rộng dần:

- Bước 10mm, tối đa 5 bước
- Chỉ mở rộng phải + dưới → origin cố định
- Chỉ chấp nhận khi layout check PASS + 0 hard violation
- Không bước nào pass → không export
- Outline mới chỉ ghi vào PCB copy

### Rip-up và retry (`autorouting/engine.py`)

Net fail được thử lại sau khi net khác route xong:

- Grid rebuild từ copper thực đã route
- Clearance nới dần 1.0 → 0.75 (không thấp hơn: clearance là hard rule)
- Chỉ tính khi retry thành công

---

## 6. Hạn chế đã biết

1. **Grid router đơn giản** — không có rip-up/reroute đầy đủ, không negotiated
   congestion. Board mật độ cao (stickhub 16.6×40.1mm, 94 footprints) không
   route được với grid 0.5mm.
2. **Chỉ sắp xếp component có trong schematic** — footprint PCB-only giữ nguyên
   vị trí. Board demo đa kênh có 88 footprint ngoài schematic.
3. **Dangling warning** — grid step chưa khớp tâm pad, track dừng ở cell gần nhất.
4. **Không verify** — impedance, crosstalk, differential pair matching, khả năng
   chịu dòng của track.
5. **DRC error còn lại** — starved_thermal và clearance trên board demo do zone
   fill và pad sát nhau; đây là lỗi thật cần con người xem xét.

---

## 7. Trạng thái repository

**Commit gần nhất:**

```
df9f270 fix(autolayout): measure real courtyards and grow the board when needed
c4684bb feat(layout): compact placement, layout quality gate and routing retries
9c634f8 fix(autolayout): keep edge connectors inside the board and always export
dc2ea50 fix(autorouting): correct routing geometry and DRC comparison on real boards
0c11111 chore: add python -m phase1 entry point and ignore .idea
cbf3583 feat(autorouting): PCB intelligent auto-routing engine
```

**Test:** 705 pass
**Working tree:** sạch (trừ `.gitignore` thêm `demo_projects/`)

---

## 8. Cách chạy

```bash
# Cài đặt
python -m venv .venv
.venv\Scripts\activate
pip install -e .

# Phân tích đầy đủ
phase1 analyze project.kicad_sch --output analysis_output

# Auto-layout
phase1 autolayout project.kicad_sch --pcb project.kicad_pcb --iterations 8000

# Auto-routing
phase1 route project.kicad_sch --pcb project.kicad_pcb --step 0.5

# GUI
phase1 gui
```

**Lưu ý:** `kicad-cli` cần có trên PATH hoặc truyền `--kicad-cli`.

---

## 9. Đánh giá trung thực

**Điểm mạnh:**
- Kiến trúc rõ ràng, 705 test pass
- Hard constraint được tôn trọng: không bao giờ báo PASS khi chưa verify
- Tìm và sửa 16 bug thật qua test trên board thật
- Layout quality gate và board growth hoạt động đúng

**Điểm yếu:**
- Routing completion thấp trên board đã layout sẵn (40–87%)
- Không route được board mật độ cực cao
- Còn DRC error (starved_thermal, clearance) cần xử lý thủ công
- Chưa có rip-up/reroute đầy đủ

**Kết luận:** Engine hoạt động đúng như thiết kế — grid router đơn giản với
constraint đầy đủ. Để đạt chất lượng production cần thêm rip-up/reroute,
negotiated congestion và grid mịn hơn.
