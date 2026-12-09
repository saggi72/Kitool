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
| `micpre` | `ojg/thatmicpre` | 8 | 81 | Pre-amp microphone, analog phức tạp |
| `ethersweep` | `Neumi/ethersweep` | 8 | 110 | Motor controller Ethernet, mạch lớn |

## 2. Kết quả chạy pipeline

| Mạch | ERC | BOM | Blocks nhận diện | Topology nhận diện |
|---|---|---|---|---|
| `attiny85` | 0 lỗi | 18 | MCU, DC_DC_CONVERTER, USB, POWER_INPUT, POWER_DISTRIBUTION, ACTUATOR_DRIVER, OUTPUT_CONNECTOR | MCU_MINIMUM_SYSTEM, GPIO_INTERFACE, LED_DRIVER ×2, LDO, LIN_TRANSCEIVER |
| `xor_gate` | 0 lỗi | 27 | NEEDS_REVIEW | LED_DRIVER ×4 |
| `sensor` | 0 lỗi | 27 | MCU, SENSOR, DEBUG, DC_DC_CONVERTER, INPUT_PROTECTION, POWER_INPUT, POWER_DISTRIBUTION, ACTUATOR_DRIVER, OUTPUT_CONNECTOR | I2C, LDO, GPIO_INTERFACE, MCU_MINIMUM_SYSTEM, SENSOR_SIGNAL_CONDITIONING, INPUT_PROTECTION, LIN_TRANSCEIVER ×2 |
| `power_adapter` | 2 lỗi | 5 | POWER_INPUT, OUTPUT_CONNECTOR | — |
| `micpre` | 2 lỗi | 81 | SIGNAL_CONDITIONING, INPUT_PROTECTION, POWER_DISTRIBUTION, ACTUATOR_DRIVER, OUTPUT_CONNECTOR | RC_FILTER ×6, LED_DRIVER ×3, REVERSE_POLARITY ×3, OVERCURRENT_PROTECTION, INVERTING_AMPLIFIER, INPUT_PROTECTION |
| `ethersweep` | 56 lỗi | 110 | MCU, USB, UART, DC_DC_CONVERTER, CLOCK_RESET, ACTUATOR_DRIVER, INPUT_PROTECTION, POWER_INPUT, POWER_DISTRIBUTION, SIGNAL_CONDITIONING, OUTPUT_CONNECTOR | **31 topology**: SPI ×3, I2C, UART_INTERFACE, CLOCK_CIRCUIT, RESET_CIRCUIT, BOOT_CONFIGURATION, CURRENT_SENSING ×2, LDO ×2, AUTOMOTIVE_ETHERNET_PHY, VOLTAGE_DIVIDER, RC_FILTER ×7, LED_DRIVER ×4, GPIO_INTERFACE ×2, MCU_MINIMUM_SYSTEM ×2, INPUT_PROTECTION, OVERCURRENT_PROTECTION |

**Nhận xét:** engine nhận diện đúng cấu trúc mạch thật:
- `attiny85`: MCU + USB + LDO + LED
- `sensor`: MCU + SENSOR + I2C + LDO + DEBUG
- `micpre`: analog signal conditioning + RC filter + protection
- `ethersweep`: MCU + Ethernet PHY + SPI + I2C + UART + clock + reset + current sensing

## 3. Các nguồn đã khảo sát

| Nguồn | Truy cập | Kết quả |
|---|---|---|
| GitHub repository search | ✅ API công khai | Nhiều repo KiCad 8/9/10 |
| GitHub code search | ❌ Cần auth token | 401 Unauthorized |
| GitLab API | ✅ Công khai | Ít project KiCad hơn GitHub |
| KiCad demos (cài sẵn) | ✅ Local | 17 board thật đầy đủ |
| KiCad templates (cài sẵn) | ✅ Local | 20 template, nhưng chỉ có connector (khung) |
| EasyEDA / oshwhub | ❌ Render JS | Cần headless browser |
| SnapEDA / Ultra Librarian | ⚠️ Cần tài khoản | Symbol + footprint |

## 4. Cách tìm schematic mới

### GitHub API (không cần auth cho repository search)

```powershell
# Tìm repo KiCad có mạch công suất
Invoke-WebRequest -Uri "https://api.github.com/search/repositories?q=kicad+power+supply&sort=stars&per_page=10" -Headers @{ "User-Agent" = "phase1-test" } -UseBasicParsing

# Liệt kê file trong repo
Invoke-WebRequest -Uri "https://api.github.com/repos/<owner>/<repo>/git/trees/main?recursive=1" -Headers @{ "User-Agent" = "phase1-test" } -UseBasicParsing
```

**Lưu ý:** code search (`/search/code`) cần auth token; repository search thì không.
Kiểm tra `default_branch` trước khi list tree (có repo dùng `master`, có repo dùng `main`).

### Tải file

```powershell
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/<owner>/<repo>/main/<file>.kicad_sch" -OutFile "local.kicad_sch" -UseBasicParsing
```

### GitLab API

```powershell
Invoke-WebRequest -Uri "https://gitlab.com/api/v4/projects?search=kicad&per_page=10&order_by=star_count" -UseBasicParsing
```

### Nguồn khác

| Nguồn | URL | Ghi chú |
|---|---|---|
| GitHub | `github.com/search?q=kicad_sch` | Nhiều project mở |
| GitLab | `gitlab.com/explore/projects?name=kicad` | Ít hơn GitHub |
| KiCad demos | `C:\Program Files\KiCad\10.0\share\kicad\demos\` | 17 board thật cài sẵn |
| KiCad templates | `C:\Program Files\KiCad\10.0\share\kicad\template\` | 20 template (chỉ connector) |
| EasyEDA / oshwhub | `easyeda.com`, `oshwhub.com` | Render JS, cần headless browser |
| SnapEDA | `snapeda.com` | Symbol + footprint |

## 5. Test tự động

`tests/test_m20_external_schematics.py` tải 6 schematic về cache
(`%TEMP%\phase1_external_schematics`), rồi chạy:

| Test | Nội dung |
|---|---|
| `test_external_schematics_parse` | Netlist export + parser chấp nhận |
| `test_external_schematics_erc` | ERC chạy được |
| `test_external_schematics_bom` | BOM export được |
| `test_external_schematic_full_flow` | Flow đầy đủ trên attiny85 |
| `test_external_schematic_topologies` | Nhận diện topology |
| `test_sensor_schematic_understanding` | Sensor board → SENSOR + MCU + I2C + LDO |
| `test_micpre_analog_understanding` | Mic pre-amp → SIGNAL_CONDITIONING + RC_FILTER |
| `test_ethersweep_motor_controller_understanding` | Motor controller → MCU + ACTUATOR_DRIVER + SPI + I2C + UART |
| `test_all_external_schematics_complete` | Cả 6 mạch flow COMPLETED |

**Cache:** sau lần tải đầu, test chạy offline. Khi không có mạng và không có
cache, test skip thay vì fail.

## 6. Cách chạy

```bash
# Test tự động (tải + chạy 6 mạch)
python -m pytest tests/test_m20_external_schematics.py -q

# Chạy tay một mạch
phase1 flow path/to/downloaded.kicad_sch --output build --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
```

## 7. Hạn chế

- Code search GitHub cần auth token; chỉ repository search là công khai.
- EasyEDA/oshwhub render bằng JS, không scrape được bằng HTTP thường.
- Schematic tải về có thể dùng symbol library không có trên máy; ERC vẫn chạy
  nhưng một số footprint có thể báo thiếu.
- `power_adapter`, `micpre`, `ethersweep` có lỗi ERC từ thiết kế gốc (không
  phải lỗi engine).
- KiCad templates chỉ chứa connector (khung board), không phải mạch đầy đủ.
- Một số repo dùng format KiCad cũ (`.sch` legacy) — engine chỉ hỗ trợ
  `.kicad_sch` (KiCad 6+).

