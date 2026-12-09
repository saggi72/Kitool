# Hướng dẫn chạy — Phase 1 Circuit Intelligence Engine

Tài liệu này hướng dẫn cài đặt, kiểm tra môi trường và chạy toàn bộ các lệnh
của engine: phân tích mạch, ERC, xuất BOM, auto-layout, auto-routing và flow
tự động từ schematic đến PCB đã nối dây.

## 1. Yêu cầu hệ thống

| Thành phần | Yêu cầu |
|---|---|
| Python | 3.10 trở lên |
| KiCad | 10.x (cần `kicad-cli` cho ERC, BOM, export netlist, DRC) |
| Thư viện | PyYAML, sexpdata (cài tự động khi `pip install -e .`) |
| GUI (tuỳ chọn) | PyQt6 (`pip install -e ".[gui]"`) |

KiCad mặc định cài tại `C:\Program Files\KiCad\10.0\`. Nếu `kicad-cli` không
có trên PATH, truyền đường dẫn qua `--kicad-cli` ở mọi lệnh.

## 2. Cài đặt

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -e .
```

## 3. Kiểm tra môi trường

```bash
phase1 doctor
phase1 doctor --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
phase1 config
```

- `doctor` kiểm tra Python, PyYAML, `kicad-cli`, thư mục config và cấu hình AI.
- `config` kiểm tra các file YAML cấu hình (block rules, hierarchy, validation
  rules, AI) và báo lỗi nếu file hỏng.

## 4. Phân tích mạch (analyze)

```bash
phase1 analyze path/to/project.kicad_sch --output analysis_output
```

Với Pin Logic và KiCad CLI chỉ định:

```bash
phase1 analyze project.kicad_sch \
  --pin-logic pin_logic.yaml \
  --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" \
  --output analysis_output
```

Tắt AI cục bộ: thêm `--no-ai`.

## 5. ERC — kiểm tra lỗi điện (M16)

```bash
phase1 erc project.kicad_sch --output build
```

- Chạy `kicad-cli sch erc` ở chế độ chỉ đọc, không sửa schematic.
- Kết quả ghi vào `build/erc_report.json`.
- **Exit code 2 khi có lỗi ERC** — dùng được để chặn CI.

## 6. BOM — xuất danh sách linh kiện (M16)

```bash
phase1 bom project.kicad_sch --output build
```

Tuỳ chọn:

```bash
phase1 bom project.kicad_sch --output build \
  --fields "Reference,Value,Footprint,QUANTITY,DNP" \
  --group-by "Value,Footprint" \
  --exclude-dnp
```

- Kết quả ghi vào `build/bom.csv`.
- Reference dạng dải (`R1-R4`) được mở rộng thành từng linh kiện.

## 7. Flow đầy đủ — schematic → PCB nối dây (M16)

Một lệnh chạy toàn bộ chuỗi: ERC → BOM → phân tích → auto-layout →
auto-routing → mở KiCad.

```bash
phase1 flow project.kicad_sch \
  --pcb project.kicad_pcb \
  --autolayout \
  --route \
  --open \
  --output build
```

Các bước và file kết quả:

| Bước | File kết quả |
|---|---|
| `erc` | `build/erc_report.json` |
| `bom` | `build/bom.csv` |
| `analysis` | `build/<project>/<timestamp>_<hash>/` (bộ file M08) |
| `autolayout` | `build/optimized_board.kicad_pcb` |
| `routing` | `build/routed_board.kicad_pcb` + `build/autorouting/` (7 file báo cáo) |
| `open` | mở `pcbnew`/`eeschema` (chạy nền, CLI trả về ngay) |

Tuỳ chọn hữu ích:

```bash
--no-erc            # bỏ qua ERC
--no-bom            # bỏ qua BOM
--no-analysis       # chỉ ERC + BOM + PCB
--iterations 2000   # số vòng tối ưu auto-layout
--seed 42           # seed auto-layout
--step 1.0          # bước lưới routing (mm)
--max-nets 20       # giới hạn số net cần nối
--time-limit 120    # giới hạn thời gian routing (giây)
```

Lỗi ở bước tuỳ chọn không làm dừng flow; chỉ bước `analysis` là bắt buộc.
File schematic và PCB gốc **không bao giờ bị sửa**.

### Ví dụ thực tế: routing board chưa nối dây

Board `demo_projects/ecc83/unrouted_board.kicad_pcb` (15 footprint, 0 track)
được nối dây bằng lệnh:

```bash
phase1 flow demo_projects/ecc83/unrouted_board.kicad_pcb \
  --pcb demo_projects/ecc83/unrouted_board.kicad_pcb \
  --route --no-analysis --no-erc --no-bom \
  --output output/ecc83 \
  --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" \
  --step 0.5 --time-limit 180
```

Kết quả: 8 net nối xong, 168.6 mm track, 0 vi phạm DRC mới.
Board kết quả: `output/ecc83/routed_board.kicad_pcb` (97 track).

Lưu ý: `--autolayout` cần schematic thật (để lấy ngữ cảnh mạch); nếu chỉ có
PCB thì bỏ `--autolayout` và chạy routing trực tiếp trên board có sẵn.

### Ví dụ thực tế: flow đầy đủ trên demo KiCad

Demo `interf_u` của KiCad có cả schematic và PCB:

```bash
phase1 flow "C:/Program Files/KiCad/10.0/share/kicad/demos/interf_u/interf_u.kicad_sch" \
  --pcb "C:/Program Files/KiCad/10.0/share/kicad/demos/interf_u/interf_u.kicad_pcb" \
  --route \
  --output output/interf_u \
  --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
```

Kết quả: ERC 0 lỗi, BOM 24 dòng, routing 110 net (board đã nối sẵn),
DRC PASS với 0 vi phạm mới.

## 8. Các lệnh khác

```bash
phase1 understand project.kicad_sch      # hiểu mạch + knowledge base (M09)
phase1 review project.kicad_sch          # đánh giá thiết kế (M10)
phase1 layout project.kicad_sch --pcb project.kicad_pcb    # chuẩn bị layout (M12)
phase1 pcb-review project.kicad_sch --pcb project.kicad_pcb # review PCB (M13)
phase1 autolayout project.kicad_sch --pcb project.kicad_pcb # auto-layout (M14)
phase1 route project.kicad_sch --pcb project.kicad_pcb      # auto-routing (M15)
phase1 validate project.kicad_sch        # chỉ chạy validation
phase1 export project.kicad_sch --format manifest.json
phase1 inspect project.kicad_sch         # tóm tắt mức parser
phase1 gui                               # giao diện desktop (M11)
```

## 9. Mạch demo có sẵn

Ba mạch KiCad 10 thật được sinh tự động (công suất, điều khiển, tín hiệu),
mỗi mạch có cả schematic và PCB:

```bash
python tests/demo_circuits/generate_demos.py
"C:/Program Files/KiCad/10.0/bin/python.exe" tests/demo_circuits/generate_pcbs.py
```

| Mạch | Chức năng |
|---|---|
| `power_module` | Buck converter 12V → 5V 3A (LM2596S-5, SS34, 33uH, TVS, fuse) |
| `control_module` | ATtiny85 + reset + LED + driver relay (BC817) |
| `signal_module` | LM358 khuếch đại không đảo + lọc RC vào/ra |

Chạy thử toàn bộ chuỗi trên mạch công suất:

```bash
phase1 flow tests/demo_circuits/power_module.kicad_sch --output build
phase1 erc tests/demo_circuits/power_module.kicad_sch --output build
phase1 bom tests/demo_circuits/power_module.kicad_sch --output build
```

Cả ba mạch đều qua ERC với **0 lỗi** và PCB qua DRC với **0 vi phạm**.

### Routing PCB demo

```bash
phase1 flow tests/demo_circuits/power_module.kicad_sch \
  --pcb tests/demo_circuits/power_module.kicad_pcb \
  --route --no-analysis --no-erc --no-bom \
  --output output/power_module-pcb \
  --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" \
  --step 0.25 --time-limit 180
```

| Board | Net nối | Hoàn thành | DRC |
|---|---|---|---|
| `power_module` | 6/6 | 100% | PASS, 0 vi phạm mới |
| `control_module` | 8/8 | 100% | PASS, 0 vi phạm mới |
| `signal_module` | 8/8 | 100% | PASS, 0 vi phạm mới |

Thứ tự đặt linh kiện theo bộ luật trong `tests/demo_circuits/placement_rules.py`
(R1 connector trước, R2 flow tín hiệu, R3 decoupling cạnh IC, R4 cụm tín hiệu,
R5 chuỗi nguồn, R6 cụm net). `select_placement.py` thử nhiều biến thể
placement và giữ bản route tốt nhất.

## 10. Chạy test

```bash
# Toàn bộ test suite
python -m pytest -q

# Chỉ test cho flow KiCad (ERC/BOM/flow)
python -m pytest tests/test_m16_kicad_flow.py -q

# Chỉ test cho 3 mạch demo
python -m pytest tests/test_m17_demo_circuits.py -q

# Chỉ test cho PCB demo
python -m pytest tests/test_m17_demo_pcbs.py -q
```

Test cần KiCad sẽ tự bỏ qua (skip) nếu không tìm thấy `kicad-cli`.

## 11. Cấu trúc output phân tích

```
analysis_output/<project>/<timestamp>_<config_hash8>/
├── circuit_model.json       mô hình mạch hợp nhất
├── components.json          danh sách linh kiện
├── connectivity_graph.json  đồ thị kết nối
├── functional_blocks.json   phân khối chức năng
├── power_tree.json          cây phân phối nguồn
├── signal_paths.json        đường tín hiệu
├── validation_report.json   kết quả validation (+ ERC nếu chạy flow)
├── ai_analysis.json         kết quả AI cục bộ (nếu bật)
├── conflicts.json           xung đột cần review
├── pipeline_log.json        trạng thái từng bước + thời gian
├── manifest.json            phiên bản, hash, trạng thái
├── analysis_report.html     báo cáo HTML
├── understanding/           hiểu mạch + knowledge base (M09)
└── review/                  đánh giá thiết kế (M10)
```

## 12. Xử lý lỗi thường gặp

| Lỗi | Cách xử lý |
|---|---|
| `kicad-cli not found` | Thêm `--kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"` hoặc thêm `bin` của KiCad vào PATH |
| `phase1 erc` trả về exit code 2 | Có lỗi ERC — xem `erc_report.json` để biết chi tiết |
| `Schematic file does not exist` | Kiểm tra đường dẫn; dùng đường dẫn tuyệt đối nếu cần |
| `No .kicad_pcb file provided` | Bước autolayout/routing cần `--pcb project.kicad_pcb` |
| `Auto-layout did not produce a board` | Board quá nhỏ hoặc thiếu footprint — xem `reason` trong output flow |
| ERC báo `lib_symbol_mismatch` | Cảnh báo do symbol nhúng khác thư viện gốc — không phải lỗi chặn |
| AI không chạy | Kiểm tra `src/phase1/config/ai.yaml`; engine vẫn chạy đầy đủ khi tắt AI |
