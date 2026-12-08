# Kết quả chạy 3 mạch demo

Báo cáo tổng hợp kết quả `phase1 flow` trên ba mạch demo: mạch công suất,
mạch điều khiển và mạch tín hiệu. Sinh tự động bởi
`tests/demo_circuits/summarize_results.py`.

| Mạch | ERC lỗi | ERC cảnh báo | BOM | Linh kiện | Net | Validation |
|---|---|---|---|---|---|---|
| `power_module` | 0 | 24 | 12 rows | 12 | 6 | WARNING |
| `control_module` | 0 | 22 | 10 rows | 10 | 11 | WARNING |
| `signal_module` | 0 | 20 | 10 rows | 10 | 8 | WARNING |

## Kết quả routing PCB

| Board | Track trước | Track sau | Net nối | Chiều dài | Via | DRC mới |
|---|---|---|---|---|---|---|
| `ecc83/unrouted_board` | 0 | 97 | 8 | 168.6 mm | 0 | 0 vi phạm (PASS) |
| `interf_u` (đã nối sẵn) | 731 | 731 | 110 | — | 84 | 0 vi phạm (PASS) |

- `ecc83`: board chưa nối dây được routing bằng
  `phase1 flow ... --route --no-analysis --no-erc --no-bom --step 0.5`.
  Kết quả: 8/8 net nối xong, 0 vi phạm DRC mới.
- `interf_u`: demo KiCad có cả schematic + PCB; flow đầy đủ chạy ERC (0 lỗi),
  BOM (24 dòng), phân tích và routing. Board đã nối sẵn nên routing xác nhận
  100% hoàn thành, DRC PASS.

## power_module

- Thư mục kết quả: `output\power_module\power_module\20261208T092847Z_40680a86`
- ERC: 0 lỗi, 24 cảnh báo (24 vi phạm, KiCad 10.0.7)
- Khối chức năng: `ACTUATOR_DRIVER`, `DC_DC_CONVERTER`, `INPUT_PROTECTION`, `NEEDS_REVIEW`, `OUTPUT_CONNECTOR`, `POWER_DISTRIBUTION`, `SIGNAL_CONDITIONING`
- Topology nhận diện: RC_FILTER (CONFIRMED), RC_FILTER (CONFIRMED), LED_DRIVER (CONFIRMED), INPUT_PROTECTION (CONFIRMED), LDO (CONFIRMED), OVERCURRENT_PROTECTION (CONFIRMED)
- Validation: WARNING (28 findings, 24 từ ERC)
- Review thiết kế: 16 findings, rủi ro tổng thể: HIGH

## control_module

- Thư mục kết quả: `output\control_module\control_module\20261208T092855Z_40680a86`
- ERC: 0 lỗi, 22 cảnh báo (22 vi phạm, KiCad 10.0.7)
- Khối chức năng: `ACTUATOR_DRIVER`, `MCU`, `NEEDS_REVIEW`, `OUTPUT_CONNECTOR`, `POWER_DISTRIBUTION`
- Topology nhận diện: GPIO_INTERFACE (CONFIRMED), MCU_MINIMUM_SYSTEM (PARTIAL_MATCH), LED_DRIVER (CONFIRMED)
- Validation: WARNING (30 findings, 22 từ ERC)
- Review thiết kế: 18 findings, rủi ro tổng thể: HIGH

## signal_module

- Thư mục kết quả: `output\signal_module\signal_module\20261208T092900Z_40680a86`
- ERC: 0 lỗi, 20 cảnh báo (20 vi phạm, KiCad 10.0.7)
- Khối chức năng: `NEEDS_REVIEW`, `OUTPUT_CONNECTOR`, `POWER_INPUT`, `SENSOR`, `SIGNAL_CONDITIONING`
- Topology nhận diện: INVERTING_AMPLIFIER (PARTIAL_MATCH), RC_FILTER (CONFIRMED), RC_FILTER (CONFIRMED), SENSOR_SIGNAL_CONDITIONING (CONFIRMED)
- Validation: WARNING (23 findings, 20 từ ERC)
- Review thiết kế: 19 findings, rủi ro tổng thể: HIGH
