# Trạng thái dự án — Phần còn tồn đọng và đang triển khai

Báo cáo này liệt kê những gì còn tồn đọng (chưa làm hoặc chưa hoàn chỉnh) và
những gì đang triển khai dở trong dự án Phase 1 Circuit Intelligence Engine.

Ngày kiểm tra: 2026-12-09

## 1. Tổng quan trạng thái

| Hạng mục | Trạng thái |
|---|---|
| Module M01–M20 | Hoàn thành |
| Test suite | 870 tests pass |
| Pyflakes | 149 cảnh báo (không phải lỗi) |
| Working tree | Sạch |
| Remote | Đã push lên `saggi72/Kitool` |

## 2. Phần còn tồn đọng

### 2.1 Acceptance checklist chưa tick (2 mục)

Từ `docs/PHASE1_ACCEPTANCE.md`:

| Mục | Nội dung | Ghi chú |
|---|---|---|
| M01 | Test ít nhất 1 project từ KiCad major version đích | **Đã làm được** trong M20 (6 schematic thật từ GitHub chạy qua pipeline), nhưng checklist chưa cập nhật |
| M05 | Cơ chế user override cho block assignment | Chưa triển khai — cần thiết kế trước khi tích hợp production |

### 2.2 Cảnh báo pyflakes (149 dòng)

Không phải lỗi chức năng, nhưng là code smell cần dọn:

| Loại | Số lượng | Ví dụ |
|---|---|---|
| Import thừa trong `src/` | 92 | `models.py`: `asdict`, `is_dataclass`; `review/*.py`: nhiều constant findings |
| Import thừa trong `tests/` | 57 | `test_m13_pcb_review.py`: 8 import không dùng |
| Biến gán nhưng không dùng | ~30 | `ground_nets`, `power_nets`, `evidence` trong `review/*.py` |

**Ảnh hưởng:** không ảnh hưởng chức năng, chỉ làm code khó đọc hơn.

### 2.3 Track sizing chưa tích hợp vào pipeline

`src/phase1/pcb/track_sizing.py` là module độc lập, **chưa được gọi từ
pipeline chính**. Hiện chỉ chạy qua script `track_sizing_report.py`.

**Cần làm:** tích hợp `check_routing_rules()` vào bước review PCB (M13) để
tự động phát hiện track quá nhỏ khi chạy `phase1 pcb-review`.

### 2.4 Net class chưa tự động sinh

Net class (Power 0.8mm, Signal 0.25mm) hiện được **hard-code** trong
`generate_pcbs.py`. Chưa có logic tự động chọn net class theo dòng điện.

**Cần làm:** đọc dòng điện từ datasheet/schematic → tự động tính net class.

### 2.5 Router heuristic còn giới hạn

| Hạn chế | Chi tiết |
|---|---|
| A* trên lưới | Không route được một số net trên board rất nhỏ |
| Không có via stitching | Chưa tự động thêm via nối ground plane |
| Không có differential pair routing | Chưa route cặp vi sai với length matching |
| Không có impedance control | Chưa tính trở kháng theo stackup |

### 2.6 GUI chưa có tính năng đầy đủ

| Tính năng | Trạng thái |
|---|---|
| Schematic viewer | Có, nhưng không highlight component (giới hạn SVG KiCad) |
| PCB 3D viewer | Chưa có (chỉ render qua CLI) |
| Interactive routing | Chưa có (chỉ auto-routing) |
| Undo/redo | Chưa có |

## 3. Phần đang triển khai

### 3.1 Track sizing report — vừa sửa

**Vấn đề phát hiện:** báo cáo dùng 1 oz copper cho power module, nhưng board
thực tế dùng 2 oz → báo 5 fail sai.

**Đã sửa:** thêm `COPPER_OZ` map, power module dùng 2 oz.

**Kết quả mới:**

| Board | Pass | Fail | Not verified | Trạng thái |
|---|---|---|---|---|
| `power_module` | 22 | **0** | 6 | NOT_VERIFIED |
| `control_module` | 24 | **0** | 3 | NOT_VERIFIED |
| `signal_module` | 24 | **0** | 3 | NOT_VERIFIED |

**Not verified** là do thiếu dữ liệu (không phải lỗi):
- RT-003: không có điện áp net
- RT-005: không có net cần match length
- RT-004: không có minimum via drill từ nhà sản xuất

### 3.2 External schematics — mở rộng liên tục

Đã test 6 schematic thật từ GitHub. Có thể thêm nhiều hơn:

| Nguồn tiềm năng | Ghi chú |
|---|---|
| GitHub repository search | Hoạt động, còn nhiều repo chưa test |
| GitLab | Ít project KiCad |
| KiCad demos | 17 board, đã test 5 |
| KiCad templates | 20 template, chỉ có connector |

### 3.3 Placement optimization — đang tinh chỉnh

Hiện đạt close ratio 0.137–0.222 (vượt tham chiếu 0.078). Có thể cải thiện:

| Hướng | Ý tưởng |
|---|---|
| Weighted clustering | Ưu tiên net quan trọng (power, clock) hơn net phụ |
| Thermal-aware | Đặt linh kiện tỏa nhiệt xa nhau |
| Signal integrity | Đặt linh kiện high-speed gần nhau |

## 4. Việc cần làm tiếp theo (ưu tiên)

### Ưu tiên cao

1. **Tích hợp track sizing vào M13 review** — tự động phát hiện track nhỏ
2. **Cập nhật acceptance checklist** — tick M01 (đã test KiCad thật qua M20)
3. **Dọn pyflakes** — xóa import/biến thừa (149 dòng)

### Ưu tiên trung bình

4. **User override cho block assignment** (M05)
5. **Net class tự động** theo dòng điện
6. **Via stitching** cho ground plane

### Ưu tiên thấp

7. **Differential pair routing** với length matching
8. **Impedance control** theo stackup
9. **GUI 3D viewer**
10. **Undo/redo trong GUI**

## 5. Những gì đã hoàn thành tốt

| Hạng mục | Kết quả |
|---|---|
| Pipeline M01–M20 | Hoàn chỉnh, 870 tests pass |
| 3 demo boards | 100% routed, DRC PASS, close ratio vượt tham chiếu |
| 6 schematic thật | ERC 0 lỗi trên 3 mạch, nhận diện đúng 31 topology |
| Track sizing IPC-2221B | 41 tests, giá trị chuẩn xác |
| Placement rules | 6 luật, 17 tests |
| Reference analysis | 12 board thật KiCad |
| Tài liệu | 16 file Markdown đầy đủ |

## 6. Kết luận

Dự án đã hoàn thành **phần lõi** của Phase 1 với chất lượng cao:

- **870 tests pass** — độ phủ tốt
- **Chạy được trên mạch thật** — không chỉ mạch mẫu
- **Tuân thủ chuẩn IPC-2221B** — kích thước dây chính xác
- **Placement vượt board thật** — gom cụm tốt hơn người thiết kế

Phần tồn đọng chủ yếu là:
- **Code smell** (pyflakes) — không ảnh hưởng chức năng
- **Tính năng nâng cao** (differential pair, impedance, via stitching)
- **Tích hợp** (track sizing vào pipeline, net class tự động)
- **GUI** (3D viewer, undo/redo)

Đây là những cải tiến cho phase tiếp theo, không phải lỗi chặn.
