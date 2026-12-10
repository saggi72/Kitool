# Hướng Dẫn Sử Dụng Kitool — Phase 1 Circuit Intelligence

**Cập nhật:** 2026-12-10
**Phiên bản:** 0.7.0 (M01–M25)

---

## 1. Giới thiệu

Kitool là công cụ phân tích và thiết kế PCB tự động cho KiCad:

- Phân tích mạch điện (circuit intelligence)
- Nhận diện khối chức năng (functional blocks)
- Review thiết kế PCB (DRC, placement, routing, thermal...)
- Tính toán track sizing theo IPC-2221B
- Auto-layout và auto-routing PCB
- Kiểm tra PCB bằng hình ảnh (vision inspection)
- Đề xuất cải thiện placement (placement feedback)

**Nguyên tắc:** KiCad data luôn là nguồn chính xác (authoritative). Tool chỉ quan sát, phân tích và đề xuất — không tự ý sửa file gốc.

---

## 2. Cài đặt

### 2.1 Yêu cầu

| Phần mềm | Phiên bản | Ghi chú |
|---|---|---|
| Python | 3.10+ | Đã có trong `.venv` |
| KiCad | 8/9/10 | Cần `kicad-cli.exe` và `pcbnew` |
| PyQt6 | 6.5+ | Cho GUI (đã cài) |
| NumPy | 1.24+ | Cho vision (đã cài) |

### 2.2 Kiểm tra môi trường

```powershell
.venv\Scripts\python.exe -m phase1.cli doctor
```

Kết quả mong đợi: `python OK`, `pyyaml OK`, `kicad_cli OK`.

Nếu `kicad_cli FAIL`: KiCad chưa có trong PATH. Tool vẫn chạy được nếu truyền đường dẫn:

```
C:\Program Files\KiCad\10.0\bin\kicad-cli.exe
```

---

## 3. Khởi động tool

### 3.1 Giao diện đồ họa (GUI)

```powershell
.venv\Scripts\python.exe main.py
```

Hoặc trong PyCharm: chuột phải `main.py` → **Run 'main'**.

Cửa sổ **"Phase 1 — Circuit Intelligence Workspace"** mở ra với 15 tab:

| Tab | Chức năng |
|---|---|
| Components | Danh sách linh kiện |
| Functional Blocks | Khối chức năng (POWER, CONTROL, COMMUNICATION...) |
| Connectivity | Đồ thị kết nối |
| Power Tree | Cây nguồn |
| Signal Flow | Luồng tín hiệu |
| Review | Review thiết kế mạch |
| AI Assistant | Trợ lý AI (tùy chọn) |
| Datasheets | Tra cứu datasheet |
| Schematic | Xem schematic SVG |
| PCB | Xem PCB |
| PCB Review | Review PCB (DRC, placement...) |
| Auto-Layout | Kết quả auto-layout |
| Routing | Kết quả auto-routing |
| Vision Inspector | Kiểm tra PCB bằng ảnh |
| Placement Feedback | Đề xuất cải thiện placement |

### 3.2 Dòng lệnh (CLI)

```powershell
.venv\Scripts\python.exe main.py --cli --help
```

Hoặc dùng trực tiếp:

```powershell
.venv\Scripts\python.exe -m phase1.cli --help
```

---

## 4. Quy trình sử dụng GUI từ đầu đến cuối

### Bước 1 — Cấu hình (lần đầu)

1. Menu **Tools → Settings...**
2. Điền **KiCad CLI path**:
   ```
   C:\Program Files\KiCad\10.0\bin\kicad-cli.exe
   ```
3. Chọn **Output directory** (mặc định `analysis_output`)
4. Bật/tắt AI nếu muốn
5. Bấm **OK**

### Bước 2 — Mở project

**File → Open Schematic...** (hoặc nút **Open** trên toolbar)

Chọn file `.kicad_sch`. Tool tự động dò file `.kicad_pcb` cùng tên cùng thư mục.

Nếu muốn dùng PCB khác (ví dụ PCB đã route):

**File → Open PCB...** → chọn file `.kicad_pcb`

### Bước 3 — Chạy phân tích

Bấm **Run Analysis** trên toolbar (hoặc menu).

Tool chạy pipeline:

```
ERC → BOM → Analysis → (Auto-layout) → (Routing)
```

Theo dõi tiến trình ở thanh dưới cùng. Khi xong:

- Tab **Components**, **Functional Blocks**, **Connectivity**... được điền dữ liệu
- Tab **Review** hiển thị findings thiết kế
- Tab **PCB Review** hiển thị findings PCB

### Bước 4 — Xem kết quả

| Muốn xem | Mở tab |
|---|---|
| Linh kiện và vai trò | Components |
| Khối chức năng | Functional Blocks |
| Nguồn điện | Power Tree |
| Lỗi thiết kế mạch | Review |
| Lỗi PCB (DRC, placement) | PCB Review |
| Kết quả auto-layout | Auto-Layout |
| Kết quả routing | Routing |

### Bước 5 — Xuất báo cáo

**File → Export Report...** hoặc **File → Open Output Folder**

Báo cáo HTML nằm trong thư mục output:

```
analysis_output/<project>/<timestamp>/
├── analysis_report.html
├── circuit_model.json
├── functional_blocks.json
├── review/design_review_report.html
├── pcb_review/pcb_review.html
├── pcb_layout/
└── autolayout/autolayout_report.html
```

---

## 5. Quy trình CLI từ đầu đến cuối

### 5.1 Phân tích mạch

```powershell
.venv\Scripts\python.exe -m phase1.cli analyze tests\demo_circuits\sensor_module.kicad_sch --output output\sensor_module --kicad-cli "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
```

### 5.2 Full flow (ERC + BOM + analysis + layout + routing)

```powershell
.venv\Scripts\python.exe -m phase1.cli flow tests\demo_circuits\sensor_module.kicad_sch --output output\sensor_module --kicad-cli "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" --pcb tests\demo_circuits\sensor_module.kicad_pcb --autolayout --route --project-name sensor_module
```

Kết quả:

```
output/sensor_module/
├── erc_report.json
├── bom.csv
├── optimized_board.kicad_pcb   ← sau auto-layout
├── routed_board.kicad_pcb      ← sau auto-routing
└── sensor_module/<timestamp>/  ← analysis + review
```

### 5.3 Auto-layout riêng

```powershell
.venv\Scripts\python.exe -m phase1.cli autolayout tests\demo_circuits\sensor_module.kicad_sch --pcb tests\demo_circuits\sensor_module.kicad_pcb --output output\sensor_module_autolayout --kicad-cli "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
```

### 5.4 Auto-routing riêng

```powershell
.venv\Scripts\python.exe -m phase1.cli route tests\demo_circuits\sensor_module.kicad_sch --pcb output\sensor_module\optimized_board.kicad_pcb --output output\sensor_module_route --kicad-cli "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" --step 1.0 --time-limit 120
```

### 5.5 PCB review

```powershell
.venv\Scripts\python.exe -m phase1.cli pcb-review tests\demo_circuits\sensor_module.kicad_sch --pcb output\sensor_module\routed_board.kicad_pcb --output output\sensor_module_review --kicad-cli "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
```

### 5.6 Các lệnh khác

| Lệnh | Chức năng |
|---|---|
| `erc` | Chạy ERC trên schematic |
| `bom` | Xuất BOM |
| `netclass` | Sinh net class theo dòng điện |
| `stitch` | Sinh via stitching cho GND |
| `diffpair` | Phát hiện differential pair |
| `override` | Quản lý user override cho block |
| `validate` | Chỉ chạy validation |
| `inspect` | Xem schematic không phân tích đầy đủ |
| `config` | Kiểm tra file cấu hình |
| `doctor` | Kiểm tra môi trường |
| `gui` | Mở GUI |

---

## 6. Vision Inspection (M24)

Kiểm tra PCB bằng hình ảnh render hoặc chụp ảnh.

### Qua GUI

1. Mở tab **Vision Inspector**
2. Load ảnh render (PNG/JPG)
3. Tool phát hiện board boundary, component regions
4. So khớp với footprint KiCad
5. Hiển thị findings PASS/FAIL/WARNING/NOT_VERIFIED

### Qua Python

```python
import sys
sys.path.insert(0, "src")
from phase1.vision.image_io import load_image
from phase1.vision.feature_detection import detect_features
from phase1.vision.inspection import run_inspection

image = load_image("output/renders/power_module-matched.png")
detection = detect_features(image)
inspection = run_inspection(board_boundary=detection.board)
print(inspection.status)
```

**Lưu ý:** ảnh render (PNG có alpha) cho kết quả tốt nhất. Ảnh chụp cần perspective correction — hiện trả NOT_VERIFIED.

---

## 7. Placement Feedback (M25)

Đề xuất cải thiện placement từ findings.

### Qua GUI

1. Mở tab **Placement Feedback**
2. Load kết quả optimization
3. Xem feedback table, candidate comparison
4. Preview vị trí gốc → đề xuất

### Qua Python

```python
import sys
sys.path.insert(0, "src")
from phase1.pcb.placement_feedback.controller import run_placement_feedback
from phase1.pcb.review.data_analyzer import analyze_pcb

model = analyze_pcb("tests/demo_circuits/sensor_module.kicad_pcb")
findings = [...]  # từ PCB review
result = run_placement_feedback(findings, model.footprints, model.board)
print(result.execution_status)
print(result.selected_candidate)
```

### Apply vào working copy

```python
from phase1.pcb.placement_feedback.apply import apply_changeset

apply_result = apply_changeset(
    "tests/demo_circuits/sensor_module.kicad_pcb",
    result.changeset,
    "output/sensor_module_working.kicad_pcb",
)
```

**Lưu ý:** PCB gốc không bao giờ bị sửa. Chỉ working copy được tạo.

---

## 8. Project demo có sẵn

| Project | Mô tả | File |
|---|---|---|
| power_module | Buck 12V→5V (LM2596) | `tests/demo_circuits/power_module.*` |
| control_module | ATtiny85 + relay | `tests/demo_circuits/control_module.*` |
| signal_module | LM358 amplifier | `tests/demo_circuits/signal_module.*` |
| sensor_module | ATtiny85 thermostat + NTC | `tests/demo_circuits/sensor_module.*` |

Mở bằng KiCad: chọn file `.kicad_pro` tương ứng.

---

## 9. Xử lý sự cố

| Lỗi | Nguyên nhân | Cách sửa |
|---|---|---|
| `kicad-cli not found` | KiCad chưa trong PATH | Truyền `--kicad-cli "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"` |
| `pcbnew not found` | Chạy bằng Python thường | Dùng `"C:\Program Files\KiCad\10.0\bin\python.exe"` cho script cần pcbnew |
| `No .kicad_pcb file provided` | Thiếu PCB | Thêm `--pcb <file>` |
| `Layout quality check failed` | Auto-layout không đạt | Tăng `--iterations`, đổi `--seed` |
| `ImportError: attempted relative import` | Chạy trực tiếp file trong package | Dùng `main.py` hoặc `python -m phase1.cli` |
| GUI không mở | Thiếu PyQt6 | `pip install PyQt6` |

---

## 10. Chạy test

```powershell
.venv\Scripts\python.exe -m pytest -q --no-header
```

Kết quả hiện tại: **1371 tests pass**.

Chạy riêng một milestone:

```powershell
.venv\Scripts\python.exe -m pytest tests\test_m25_controller.py -q
```

---

## 11. Cấu trúc project

```
phase1_circuit_intelligence/
├── main.py                  ← khởi động GUI/CLI
├── pyproject.toml
├── src/phase1/
│   ├── cli.py               ← CLI entry
│   ├── gui/                 ← GUI (app.py, main_window.py, panels/)
│   ├── circuit/             ← phân tích mạch
│   ├── blocks/              ← khối chức năng
│   ├── pcb/
│   │   ├── review/          ← PCB review
│   │   ├── autolayout/      ← auto-layout
│   │   ├── autorouting/     ← auto-routing
│   │   └── placement_feedback/  ← M25
│   ├── vision/              ← M24 vision
│   └── config/              ← file YAML cấu hình
├── tests/
│   ├── demo_circuits/       ← 4 project demo (sch + pcb)
│   └── test_m*.py           ← test theo milestone
├── docs/                    ← tài liệu M24, M25
└── output/                  ← kết quả chạy
```

---

## 12. Tóm tắt nhanh

```powershell
# 1. Kiểm tra môi trường
.venv\Scripts\python.exe -m phase1.cli doctor

# 2. Mở GUI
.venv\Scripts\python.exe main.py

# 3. Hoặc chạy full flow bằng CLI
.venv\Scripts\python.exe -m phase1.cli flow tests\demo_circuits\sensor_module.kicad_sch --output output\sensor_module --kicad-cli "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe" --pcb tests\demo_circuits\sensor_module.kicad_pcb --autolayout --route

# 4. Xem báo cáo
start output\sensor_module\sensor_module\<timestamp>\analysis_report.html
```
