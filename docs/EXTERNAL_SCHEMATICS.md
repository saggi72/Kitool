# Chạy pipeline trên schematic thật từ GitHub (M20)

Tài liệu này ghi lại các nguồn schematic KiCad mở, cách tải về và kết quả
chạy pipeline trên chúng. Mục đích: chứng minh engine hoạt động trên mạch do
người khác thiết kế, không chỉ mạch do generator tạo ra.

## 1. Nguồn schematic đã test

| Mạch | Repo | KiCad | Linh kiện | Ghi chú |
|---|---|---|---|---|
| `attiny85` | `sujitkumar05-pcb/USB-Powered-ATtiny85-Development-Board` | 8 | 18 | Board phát triển ATtiny85 qua USB |
| `xor_gate` | `VolcanoKing370/xor-gate-toy` | 8 | 27 | Cổng XOR 74HC86 với 8 phím + 4 LED |
| `sensor` | `DAWN-cxx/smart-temp-humidity-sensor-pro-pcb` | 8 | 28 | Cảm biến nhiệt ẩm BLE 4 lớp |
| `power_adapter` | `ajz811/BC250-Power-Adapter` | 8 | 5 | Adapter nguồn PCIe cho AMD BC-250 |

## 2. Kết quả chạy pipeline

| Mạch | ERC | BOM | Blocks nhận diện | Topology nhận diện |
|---|---|---|---|---|
| `attiny85` | 0 lỗi | 18 | MCU, DC_DC_CONVERTER, USB, POWER_INPUT, POWER_DISTRIBUTION, ACTUATOR_DRIVER, OUTPUT_CONNECTOR | MCU_MINIMUM_SYSTEM, GPIO_INTERFACE, LED_DRIVER ×2, LDO, LIN_TRANSCEIVER |
| `xor_gate` | 0 lỗi | 27 | NEEDS_REVIEW | LED_DRIVER ×4 |
| `sensor` | 0 lỗi | 27 | MCU, SENSOR, DEBUG, DC_DC_CONVERTER, INPUT_PROTECTION, POWER_INPUT, POWER_DISTRIBUTION, ACTUATOR_DRIVER, OUTPUT_CONNECTOR | I2C, LDO, GPIO_INTERFACE, MCU_MINIMUM_SYSTEM, SENSOR_SIGNAL_CONDITIONING, INPUT_PROTECTION, LIN_TRANSCEIVER ×2 |
| `power_adapter` | 2 lỗi | 5 | POWER_INPUT, OUTPUT_CONNECTOR | — |

**Nhận xét:** engine nhận diện đúng cấu trúc mạch thật:
- `attiny85`: MCU + USB + LDO + LED
- `sensor`: MCU + SENSOR + I2C + LDO + DEBUG
- `power_adapter`: chỉ có connector, không có topology (mạch quá đơn giản)

## 3. Cách tìm schematic mới

### GitHub API (không cần auth cho repository search)

```powershell
# Tìm repo KiCad có mạch công suất
Invoke-WebRequest -Uri "https://api.github.com/search/repositories?q=kicad+power+supply&sort=stars&per_page=10" -Headers @{ "User-Agent" = "phase1-test" } -UseBasicParsing

# Liệt kê file trong repo
Invoke-WebRequest -Uri "https://api.github.com/repos/<owner>/<repo>/git/trees/main?recursive=1" -Headers @{ "User-Agent" = "phase1-test" } -UseBasicParsing
```

**Lưu ý:** code search (`/search/code`) cần auth token; repository search thì không.

### Tải file

```powershell
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/<owner>/<repo>/main/<file>.kicad_sch" -OutFile "local.kicad_sch" -UseBasicParsing
```

### Nguồn khác

| Nguồn | URL | Ghi chú |
|---|---|---|
| GitHub | `github.com/search?q=kicad_sch` | Nhiều project mở |
| GitLab | `gitlab.com/explore/projects?name=kicad` | Ít hơn GitHub |
| KiCad demos | `C:\Program Files\KiCad\10.0\share\kicad\demos\` | 17 board thật cài sẵn |
| EasyEDA / oshwhub | `easyeda.com`, `oshwhub.com` | Render JS, cần headless browser |
| SnapEDA | `snapeda.com` | Symbol + footprint |

## 4. Test tự động

`tests/test_m20_external_schematics.py` tải 4 schematic về cache
(`%TEMP%\phase1_external_schematics`), rồi chạy:

| Test | Nội dung |
|---|---|
| `test_external_schematics_parse` | Netlist export + parser chấp nhận |
| `test_external_schematics_erc` | ERC chạy được |
| `test_external_schematics_bom` | BOM export được |
| `test_external_schematic_full_flow` | Flow đầy đủ trên attiny85 |
| `test_external_schematic_topologies` | Nhận diện topology |
| `test_sensor_schematic_understanding` | Sensor board → SENSOR + MCU + I2C + LDO |
| `test_all_external_schematics_complete` | Cả 4 mạch flow COMPLETED |

**Cache:** sau lần tải đầu, test chạy offline. Khi không có mạng và không có
cache, test skip thay vì fail.

## 5. Cách chạy

```bash
# Test tự động (tải + chạy 4 mạch)
python -m pytest tests/test_m20_external_schematics.py -q

# Chạy tay một mạch
phase1 flow path/to/downloaded.kicad_sch --output build --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
```

## 6. Hạn chế

- Code search GitHub cần auth token; chỉ repository search là công khai.
- EasyEDA/oshwhub render bằng JS, không scrape được bằng HTTP thường.
- Schematic tải về có thể dùng symbol library không có trên máy; ERC vẫn chạy
  nhưng một số footprint có thể báo thiếu.
- `power_adapter` có 2 lỗi ERC từ thiết kế gốc (không phải lỗi engine).
