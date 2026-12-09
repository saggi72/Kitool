# M22.2 — Automatic Net Class Engine

**Ngày:** 2026-12-09  
**Trạng thái:** Hoàn thành

---

## 1. Mục tiêu

Thay thế net class hard-code bằng engine tự động phân loại net và tính
track width theo dòng điện, tái sử dụng model IPC-2221B có sẵn.

---

## 2. Kiến trúc

### 2.1 Luồng xử lý

```
Net name + pin names + current
  → classify_net() → classification + evidence + status
  → build_net_class() → width_for_current() (IPC-2221B, không duplicate)
  → calculated_min_mm × margin → design_width_mm
  → max(design, manufacturing_min) → final width
  → NetClassSpec
```

### 2.2 Điểm tích hợp

**Pipeline stage:** `_stage_net_class()` chạy trước `_stage_pcb_review()`.

**CLI:** `phase1 netclass <schematic> --net-currents currents.json --copper-oz 2oz`

---

## 3. Phân loại net

| Classification | Evidence mạnh | Evidence yếu |
|---|---|---|
| GROUND | Pin name GND/VSS/AGND | Net name hint |
| POWER | Pin name VCC/VDD/VIN | Net name hint |
| HIGH_CURRENT | Current ≥ 1.0 A | — |
| DIFFERENTIAL | — | Net name D+/D-/CANH |
| CLOCK | — | Net name CLK/MCLK |
| ANALOG | Pin name AIN*/ADC* | — |
| SIGNAL | Current known | Communication naming |
| UNKNOWN | — | Không có evidence |

**Nguyên tắc:** Pin name > net name. Name-only match → NEEDS_REVIEW, không CONFIRMED.

---

## 4. Bốn loại width được phân biệt

| Width | Nguồn | Ví dụ (3A, 2oz) |
|---|---|---|
| `calculated_min_mm` | IPC-2221B | 0.684 mm |
| `design_width_mm` | calculated × margin, round up grid | 0.85 mm |
| `manufacturing_min_mm` | Config | 0.30 mm |
| `routed_width_mm` | PCB thực tế | (null cho đến khi review) |

**Không đồng nhất các giá trị này.**

---

## 5. Design margin

| Classification | Margin |
|---|---|
| POWER | 1.20 |
| GROUND | 1.20 |
| HIGH_CURRENT | 1.25 |
| SIGNAL | 1.00 |
| PROTECTION | 1.10 |

Margin tác động: `design_width = calculated_min × margin`, round up to 0.05mm grid.

---

## 6. Config — `net_class_rules.yaml`

```yaml
copper:
  default_oz: "1oz"
  layer: "external"
  rise_c: 10.0
margin:
  POWER: 1.20
  HIGH_CURRENT: 1.25
manufacturing_min_mm:
  POWER: 0.30
  SIGNAL: 0.15
clearance_mm:
  POWER: 0.30
  SIGNAL: 0.20
via:
  POWER: {diameter_mm: 0.8, drill_mm: 0.4}
class_names:
  POWER: "Power"
name_hints:
  ground: ["GND", "AGND", "DGND"]
  power: ["VCC", "VDD", "VIN", "+5V"]
```

---

## 7. Kết quả thực tế — power_module

```bash
phase1 netclass power_module.kicad_sch \
  --net-currents currents.json --copper-oz 2oz
```

| Class | Nets | Current | Calc | Design | Status |
|---|---|---|---|---|---|
| Ground | GND | 3.0 A | 0.684 | 0.85 | NEEDS_REVIEW |
| HighCurrent | /SW | 3.0 A | 0.684 | 0.90 | SUGGESTED |
| Power | /+5V | 3.0 A | 0.684 | 0.85 | NEEDS_REVIEW |
| Signal | /LED_A | 0.005 A | 0.0001 | 0.15 | SUGGESTED |

---

## 8. Tests — 32 tests

| Nhóm | Số test |
|---|---|
| Config loading | 4 |
| Classification | 11 |
| Width calculation | 8 |
| Generate | 6 |
| Summary | 2 |
| Real demo board | 1 |

**Kết quả:** 32 passed

---

## 9. Backward compatibility

| Hạng mục | Trạng thái |
|---|---|
| Không có current | NOT_VERIFIED, không PASS giả |
| `generate_pcbs.py` | Vẫn dùng hard-code (chưa thay) |
| Pipeline cũ | `enable_net_class=True` mặc định, stage mới |
| M13 review | Không đổi |

---

## 10. Hạn chế

| Hạn chế | Ghi chú |
|---|---|
| Chưa ghi vào `.kicad_pro` | Chỉ generate + report |
| Chưa có preview/apply mode | CLI only |
| `generate_pcbs.py` chưa dùng engine | Vẫn hard-code |
| Chưa detect conflict với user class | Chưa có |
