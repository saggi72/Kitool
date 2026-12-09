# Track sizing report

Track width every demo net needs (IPC-2221B, 1 oz external copper,
10 C rise) compared with the width the router used.

## power_module

- Source: `output\power_module-pcb\routed_board.kicad_pcb`
- Tracks: 156, vias: 11
- Widths used: 0.2 mm
- Rules: 13 pass, 5 fail, 6 not verified -> **FAIL**

| Net | Current | Required width | Capacity |
|---|---|---|---|
| `/+5V` | 3.0 A | 1.367 mm | 3.0 A |
| `/LED_A` | 0.005 A | 0.0002 mm | 0.005 A |
| `/SW` | 3.0 A | 1.367 mm | 3.0 A |
| `/VIN` | 3.0 A | 1.367 mm | 3.0 A |
| `/VIN_FUSED` | 3.0 A | 1.367 mm | 3.0 A |
| `GND` | 3.0 A | 1.367 mm | 3.0 A |

Failures:

- `RT-001` /+5V: Net /+5V carries 3.00 A but its narrowest track is 0.200 mm; 1.367 mm is required.
- `RT-001` /SW: Net /SW carries 3.00 A but its narrowest track is 0.200 mm; 1.367 mm is required.
- `RT-001` /VIN: Net /VIN carries 3.00 A but its narrowest track is 0.200 mm; 1.367 mm is required.
- `RT-001` /VIN_FUSED: Net /VIN_FUSED carries 3.00 A but its narrowest track is 0.200 mm; 1.367 mm is required.
- `RT-001` GND: Net GND carries 3.00 A but its narrowest track is 0.200 mm; 1.367 mm is required.

## control_module

- Source: `output\control_module-pcb\routed_board.kicad_pcb`
- Tracks: 152, vias: 12
- Widths used: 0.2 mm
- Rules: 21 pass, 0 fail, 3 not verified -> **NOT_VERIFIED**

| Net | Current | Required width | Capacity |
|---|---|---|---|
| `+5V` | 0.1 A | 0.0125 mm | 0.1 A |
| `/LED_A` | 0.005 A | 0.0002 mm | 0.005 A |
| `/LED_CTRL` | 0.005 A | 0.0002 mm | 0.005 A |
| `/Q1_BASE` | 0.005 A | 0.0002 mm | 0.005 A |
| `/RELAY_COIL` | 0.08 A | 0.0092 mm | 0.08 A |
| `/RELAY_CTRL` | 0.005 A | 0.0002 mm | 0.005 A |
| `/RESET` | 0.001 A | 0.0 mm | 0.001 A |
| `GND` | 0.1 A | 0.0125 mm | 0.1 A |

## signal_module

- Source: `output\signal_module-pcb\routed_board.kicad_pcb`
- Tracks: 170, vias: 12
- Widths used: 0.2 mm
- Rules: 21 pass, 0 fail, 3 not verified -> **NOT_VERIFIED**

| Net | Current | Required width | Capacity |
|---|---|---|---|
| `+5V` | 0.05 A | 0.0048 mm | 0.05 A |
| `/ADC_FILTERED` | 0.001 A | 0.0 mm | 0.001 A |
| `/AMP_OUT` | 0.001 A | 0.0 mm | 0.001 A |
| `/FB_NODE` | 0.001 A | 0.0 mm | 0.001 A |
| `/OP2_FOLLOWER` | 0.001 A | 0.0 mm | 0.001 A |
| `/SENSOR_FILTERED` | 0.001 A | 0.0 mm | 0.001 A |
| `/SENSOR_RAW` | 0.001 A | 0.0 mm | 0.001 A |
| `GND` | 0.05 A | 0.0048 mm | 0.05 A |
