# Track sizing report

Track width every demo net needs (IPC-2221B, external copper, 10 C
rise) compared with the width the router used. The power module uses
2 oz copper; the others use 1 oz.

## power_module

- Source: `output\power_module-pcb\routed_board.kicad_pcb`
- Copper: 2oz
- Tracks: 186, vias: 15
- Widths used: 0.25 mm, 0.8 mm
- Rules: 22 pass, 0 fail, 6 not verified -> **NOT_VERIFIED**

| Net | Current | Required width | Capacity |
|---|---|---|---|
| `/+5V` | 3.0 A | 0.6835 mm | 3.0 A |
| `/LED_A` | 0.005 A | 0.0001 mm | 0.005 A |
| `/SW` | 3.0 A | 0.6835 mm | 3.0 A |
| `/VIN` | 3.0 A | 0.6835 mm | 3.0 A |
| `/VIN_FUSED` | 3.0 A | 0.6835 mm | 3.0 A |
| `GND` | 3.0 A | 0.6835 mm | 3.0 A |

## control_module

- Source: `output\control_module-pcb\routed_board.kicad_pcb`
- Copper: 1oz
- Tracks: 157, vias: 15
- Widths used: 0.25 mm, 0.8 mm
- Rules: 24 pass, 0 fail, 3 not verified -> **NOT_VERIFIED**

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
- Copper: 1oz
- Tracks: 165, vias: 15
- Widths used: 0.25 mm, 0.8 mm
- Rules: 24 pass, 0 fail, 3 not verified -> **NOT_VERIFIED**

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
