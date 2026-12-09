# Luật đi dây và cách tính kích thước dây (M18)

Tài liệu này ghi lại các luật đi dây PCB thực tế và cách tính kích thước
dây theo chuẩn IPC, kèm thuật toán đã implement trong
`src/phase1/pcb/track_sizing.py`.

## 1. Kích thước dây theo dòng điện — IPC-2221B

Công thức gốc (mục 6.2):

```
I = k × ΔT^0.44 × A^0.725
```

| Ký hiệu | Ý nghĩa | Đơn vị |
|---|---|---|
| `I` | Dòng điện | A |
| `ΔT` | Độ tăng nhiệt cho phép | °C (thường 10 °C) |
| `A` | Tiết diện đồng | mil² (width × thickness) |
| `k` | Hằng số lớp | 0.048 lớp ngoài, 0.024 lớp trong |

Giải ngược để tìm chiều rộng:

```
A = (I / (k × ΔT^0.44))^(1/0.725)
width_mil = A / thickness_mil
```

### Kết quả thực tế (1 oz đồng, lớp ngoài, ΔT = 10 °C)

| Dòng | Chiều rộng cần |
|---|---|
| 0.5 A | 0.12 mm |
| 1 A | 0.30 mm |
| 2 A | 0.78 mm |
| 3 A | 1.37 mm |
| 5 A | 2.83 mm |

**Lưu ý quan trọng:** chiều rộng tỉ lệ với `I^1.379`, tức là tăng **nhanh
hơn tuyến tính**. Gấp đôi dòng cần gấp ~2.6 lần chiều rộng, không phải 2 lần.

### Ảnh hưởng của các tham số

| Thay đổi | Ảnh hưởng |
|---|---|
| Lớp trong thay vì lớp ngoài | Cần rộng hơn ~2.6 lần (k giảm một nửa) |
| 2 oz thay vì 1 oz | Cần hẹp hơn một nửa |
| ΔT 20 °C thay vì 10 °C | Cần hẹp hơn ~25% |
| IPC-2152 thay vì IPC-2221 | Cần rộng hơn ~25% (chuẩn mới bảo thủ hơn) |

## 2. Kích thước via theo dòng điện

Via dẫn dòng qua thành đồng của nó. Tiết diện thành:

```
A_wall = π × drill × plating_thickness
```

Với plating tiêu chuẩn 0.0254 mm (1 mil), áp dụng cùng công thức IPC-2221:

```
I = 0.048 × ΔT^0.44 × A_wall^0.725
```

## 3. Khoảng cách theo điện áp — IPC-2221B bảng 6-1

| Điện áp | B1 (trong) | B2 (ngoài, không phủ) | B3 (ngoài, có phủ) | B4 (>3050 m) |
|---|---|---|---|---|
| ≤ 30 V | 0.05 mm | 0.10 mm | 0.05 mm | 0.13 mm |
| 50 V | 0.10 mm | 0.60 mm | 0.13 mm | 0.60 mm |
| 150 V | 0.20 mm | 0.60 mm | 0.40 mm | 0.60 mm |
| 170 V | 0.20 mm | 1.25 mm | 0.40 mm | 1.25 mm |
| 500 V | 0.25 mm | 2.50 mm | 0.50 mm | 2.50 mm |

Giữa các mốc, giá trị được nội suy tuyến tính.

## 4. Các luật đi dây được kiểm tra

| Luật | Nội dung | Khi thiếu dữ liệu |
|---|---|---|
| RT-001 | Dây đủ rộng cho dòng điện | NOT_VERIFIED |
| RT-002 | Dây không nhỏ hơn minimum của net class | NOT_VERIFIED |
| RT-003 | Khoảng cách đủ cho điện áp | NOT_VERIFIED |
| RT-004 | Via drill không nhỏ hơn minimum nhà sản xuất | NOT_VERIFIED |
| RT-005 | Chiều dài khớp trên net cần match length | NOT_VERIFIED |
| RT-006 | Dây không nhỏ hơn minimum của board | NOT_VERIFIED |

**Nguyên tắc:** một luật không bao giờ tự động PASS khi thiếu dữ liệu — nó
trả về NOT_VERIFIED để người thiết kế biết cần bổ sung gì.

## 5. Luật bố trí linh kiện (từ M17)

| Luật | Nội dung |
|---|---|
| R1 | Connector đặt trước, nằm ở rìa board |
| R2 | Flow tín hiệu: BFS từ connector qua net tín hiệu (bỏ qua net nguồn) |
| R3 | Tụ decoupling đặt cạnh IC mà nó lọc |
| R4 | Linh kiện chia sẻ net tín hiệu với IC đặt cạnh IC |
| R5 | Chuỗi nguồn theo thứ tự input → output |
| R6 | Linh kiện nối nhau qua net tín hiệu nằm trong một khối liền |

## 6. Net class cho demo boards

Board công suất dùng **2 oz đồng** (chuẩn cho board nguồn), nên 3 A chỉ cần
0.68 mm thay vì 1.37 mm trên 1 oz:

| Class | Track width | Clearance | Via | Dùng cho |
|---|---|---|---|---|
| Power | 0.8 mm | 0.3 mm | 0.8/0.4 mm | GND, VIN, SW, +5V (3 A, 2 oz) |
| Signal | 0.25 mm | 0.2 mm | 0.6/0.3 mm | Net tín hiệu |
| Default | 0.25 mm | 0.2 mm | 0.6/0.3 mm | Net chưa phân loại |

Net class lưu trong file `.kicad_pro` (KiCad 10), không phải trong `.kicad_pcb`.

### Vì sao 2 oz?

| Phương án | Chiều rộng cho 3 A | Khả thi trên board nhỏ |
|---|---|---|
| 1 oz, 1.5 mm track | 1.37 mm cần, 1.5 mm dùng | Khó — track chiếm quá nhiều chỗ |
| 2 oz, 0.8 mm track | 0.68 mm cần, 0.8 mm dùng | Có — vẫn đủ margin, route được |

2 oz đồng đắt hơn 1 oz nhưng là lựa chọn tiêu chuẩn cho board công suất nhỏ
vì giảm một nửa chiều rộng track cần thiết.

## 7. Kết quả phân tích demo boards

Script `tests/demo_circuits/track_sizing_report.py` tính chiều rộng cần cho
từng net và so với chiều rộng router thực tế dùng. Kết quả ghi vào
`output/track_sizing/track_sizing.json` và `.md`.

Phát hiện thực tế từ lần chạy đầu (track 0.2 mm):

- Power module: net 3 A chỉ có track 0.2 mm → **chỉ chịu ~0.6 A**, thiếu
  nghiêm trọng so với yêu cầu 1.37 mm.
- Control/signal module: dòng nhỏ (≤0.1 A) nên 0.2 mm là đủ.

Đây là lý do demo boards được cập nhật để dùng net class Power 1.5 mm cho
các net nguồn.

## 8. Cách chạy

```bash
# Test thuật toán (41 tests, không cần KiCad)
python -m pytest tests/test_m18_track_sizing.py -q

# Báo cáo kích thước dây cho demo boards
python tests/demo_circuits/track_sizing_report.py
```

## 9. Tham khảo

- IPC-2221B, Generic Standard on Printed Board Design, mục 6.2 và bảng 6-1.
- IPC-2152, Standard for Determining Current Carrying Capacity in Printed
  Board Design, 2009.
- KiCad 10 file format: net class trong `.kicad_pro`, `net_settings.classes`.
