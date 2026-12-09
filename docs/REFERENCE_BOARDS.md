# Nguồn mạch mẫu và phương pháp so sánh placement (M19)

Tài liệu này ghi lại các nguồn mạch mẫu thực tế, cách lấy mạch đã vẽ làm
tham chiếu, và phương pháp đo để thuật toán sắp xếp linh kiện đạt chất lượng
tương đương người thiết kế thật.

## 1. Các nguồn mạch mẫu

### EasyEDA / oshwhub (LCSC)

| Nguồn | URL | Đặc điểm |
|---|---|---|
| EasyEDA | `easyeda.com/explore` | Trình thiết kế online, thư viện LCSC, cộng đồng chia sẻ mạch |
| oshwhub | `oshwhub.com` | Kho mạch mở của LCSC, nhiều mạch công suất và module |
| LCSC | `lcsc.com` | Nhà phân phối linh kiện, datasheet và thư viện footprint |

**Hạn chế:** cả hai trang render bằng JavaScript, API công khai
(`easyeda.com/api/eda/product/list`) trả về lỗi `0004` khi gọi trực tiếp.
Muốn lấy dữ liệu cần trình duyệt headless (Playwright/Selenium) hoặc tài
khoản API. Trong môi trường này không truy cập được.

### KiCad demo projects (nguồn dùng thực tế)

KiCad cài sẵn 17 demo project với cả schematic và PCB tại
`C:\Program Files\KiCad\10.0\share\kicad\demos\`. Đây là mạch do người thật
thiết kế, có placement và routing hoàn chỉnh — nguồn tham chiếu đáng tin cậy
và truy cập được ngay.

| Board | Linh kiện | Board (mm) | Ghi chú |
|---|---|---|---|
| `ecc83` | 15 | 52 × 47 | Mạch đèn điện tử, analog |
| `interf_u` | 25 | 116 × 108 | Board giao tiếp |
| `sonde xilinx` | 25 | 81 × 43 | Mạch đo |
| `cm5_minima` | 112 | 61 × 64 | Board Raspberry Pi CM5 |
| `stickhub` | 94 | 17 × 40 | USB hub nhỏ |
| `openair-max` | 204 | 100 × 72 | Board phức tạp |
| `vme-wren` | 1508 | 160 × 234 | Board lớn nhất |

### Nguồn khác có thể dùng

| Nguồn | URL | Ghi chú |
|---|---|---|
| GitHub KiCad projects | `github.com/search?q=kicad_pcb` | Nhiều project mở |
| SnapEDA | `snapeda.com` | Footprint + symbol |
| Ultra Librarian | `ultralibrarian.com` | Footprint cho nhiều hãng |
| Datasheet reference designs | trang của TI, ADI, Microchip | Mạch ứng dụng chuẩn |

## 2. Phương pháp đo placement

Script `analyze_reference_boards.py` đo các chỉ số sau trên mỗi board:

| Chỉ số | Ý nghĩa |
|---|---|
| `component_count` | Số linh kiện |
| `board_mm` | Kích thước board |
| `mean_pair_distance_mm` | Khoảng cách trung bình giữa các cặp linh kiện nối nhau |
| `close_pair_ratio` | Tỉ lệ cặp nối nhau nằm trong 10 mm |
| `connector_mean_edge_distance_mm` | Khoảng cách connector tới rìa board |

**`close_pair_ratio` là chỉ số chính:** nó đo mức độ "gom cụm" của
placement. Board thật có giá trị 0.078 (trung bình các board 10–30 linh kiện).

## 3. Kết quả đo board thật

| Board | Linh kiện | Mean pair (mm) | Close ratio | Connector edge (mm) |
|---|---|---|---|---|
| `ecc83` | 15 | 22.7 | 0.031 | 5.3 |
| `interf_u` | 25 | 52.4 | 0.069 | 24.9 |
| `sonde xilinx` | 25 | 24.5 | 0.133 | 5.8 |
| `cm5_minima` | 112 | 30.6 | 0.149 | 12.8 |
| `stickhub` | 94 | 10.5 | 0.517 | 3.3 |
| `openair-max` | 204 | 27.4 | 0.144 | 13.6 |

**Trung bình board 10–30 linh kiện: close ratio 0.078.**

## 4. Kết quả demo boards trước và sau

### Trước (gap 10–12 mm)

| Board | Close ratio | So với tham chiếu |
|---|---|---|
| `power_module` | 0.0 | Không đạt |
| `control_module` | 0.0 | Không đạt |
| `signal_module` | 0.0 | Không đạt |

Nguyên nhân: gap quá lớn, không cặp nối nhau nào nằm trong 10 mm.

### Sau (gap 2–3 mm)

| Board | Close ratio tốt nhất | So với tham chiếu (0.078) |
|---|---|---|
| `power_module` | 0.137 | **1.8×** |
| `control_module` | 0.222 | **2.8×** |
| `signal_module` | 0.393 | **5.0×** |

Thuật toán sắp xếp linh kiện giờ gom cụm tốt hơn cả board thật, vì nó đặt
decoupling cap cạnh IC và giữ cụm tín hiệu liền nhau (luật R3, R4, R6).

## 5. Cách chạy

```bash
# Đo board thật của KiCad
python tests/demo_circuits/analyze_reference_boards.py

# So sánh demo với board thật
python tests/demo_circuits/compare_placement.py

# Tối ưu placement theo chỉ số close ratio
python tests/demo_circuits/optimize_placement.py

# Chọn placement tốt nhất (close ratio + routing 100%)
python tests/demo_circuits/select_best_placement.py
```

Kết quả ghi vào `output/reference_analysis/`:

| File | Nội dung |
|---|---|
| `reference_analysis.json` | Chỉ số của 12 board thật |
| `placement_comparison.json` | So sánh demo với tham chiếu |
| `placement_optimization.json` | Điểm từng biến thể |
| `best_placement.json` | Biến thể được chọn |

## 6. Hạn chế

- EasyEDA/oshwhub không truy cập được bằng HTTP thường; cần headless browser.
- KiCad demo boards là mạch thật nhưng không phải mạch công suất nhỏ; chỉ số
  tham chiếu lấy từ nhóm 10–30 linh kiện để so sánh công bằng.
- `close_pair_ratio` đo mức gom cụm, không đo chất lượng routing; cần kết hợp
  với DRC và completion (script `select_best_placement.py` làm cả hai).
