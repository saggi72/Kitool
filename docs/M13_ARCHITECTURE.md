# M13 — PCB Design Rule & Layout Review Engine

## Architecture

```
pcb/review/
├── findings.py         PCB findings with severity, status, evidence, provenance
├── data_analyzer.py    tracks, vias, zones, net classes, design settings
├── drc.py              KiCad DRC integration (kicad-cli --format json)
├── connectivity.py     pad-net integrity, parity, routing presence, zone fill
├── placement.py        board boundary, courtyard overlap, edge clearance
├── zone_compliance.py  functional zone assignment, group scatter, analog separation
├── power.py            track width vs net class, current capacity (IPC-2221)
├── thermal.py          power density, spacing, copper spreading
├── routing.py          net length, vias, layer changes, differential pairs
├── dfm.py              min track, via size, annular ring, copper-to-edge
├── signal.py           long high-speed nets, clock vias, return path
├── engine.py           unified review orchestrator
├── ai_review.py        controlled local AI review
└── report.py           fifteen output files plus HTML report
```

## Data sources

| Source | Data |
|---|---|
| pcbnew (subprocess) | footprints, pads, tracks, vias, zones, net classes, design settings |
| kicad-cli pcb drc | violations, unconnected items, schematic parity |
| M12 layout output | zones, groups, board geometry, constraints |

## Finding model

Every finding carries finding ID, rule ID, category, severity, status,
description, affected component/net/footprint/layer, coordinates, evidence,
engineering rationale, recommended action, confidence, verification method and
provenance.

| Severity | Meaning |
|---|---|
| `CRITICAL` | Safety or function-breaking |
| `ERROR` | Definite manufacturing or electrical problem |
| `WARNING` | Likely problem or margin issue |
| `INFO` | Observation |

| Status | Meaning |
|---|---|
| `PASS` | Checked and clean |
| `FAIL` | Checked and failed |
| `WARNING` | Checked with a warning |
| `INFO` | Informational result |
| `NOT_VERIFIED` | Data missing; never treated as PASS |
| `NEEDS_REVIEW` | Human decision required |
| `NOT_APPLICABLE` | Check does not apply |
| `WAIVED` | Accepted by a reviewer |

## Review modules

### Connectivity (M13.2)

Pad-net assignment, schematic/PCB parity, routing presence (track, via or zone
counts as connectivity) and zone fill.

### Placement (M13.3)

Board boundary, courtyard overlap, edge clearance and locked footprints.
Copper, courtyard, fabrication and silkscreen clearances stay separate.

### Functional zones (M13.4)

Zone assignment, critical group scatter, analog separation from switching power
and connector edge proximity. Zone rules are engineering criteria, not DRC.

### Power (M13.5)

Track width against net class, board minimum width, power net via counts,
power path continuity and current capacity. Current capacity uses the IPC-2221
external layer estimate and is only computed when a current value is provided.

### Thermal (M13.6)

Power component density, spacing between heat sources and copper spreading.
Junction temperature is never claimed without a thermal model.

### Routing (M13.7)

Net length, via counts, layer changes and differential pair length matching.
Impedance is never claimed without a stackup.

### DFM (M13.8)

Board outline, minimum track width, via size, drill, annular ring and
copper-to-edge clearance. Manufacturer limits are never invented.

### Signal integrity (M13.9)

Long high-speed nets, clock via counts and ground return path. Crosstalk is
reported as NOT_VERIFIED because it needs field simulation.

### KiCad DRC (M13.10)

Runs `kicad-cli pcb drc --format json` and keeps the original KiCad type,
severity and item descriptions. The PCB file is never modified.

## Output

```
analysis_output/<project>/<analysis_id>/pcb_review/
├── pcb_analysis.json
├── connectivity_report.json
├── placement_report.json
├── functional_zone_report.json
├── power_integrity_report.json
├── thermal_report.json
├── routing_quality_report.json
├── dfm_report.json
├── signal_integrity_report.json
├── kicad_drc_report.json
├── engineering_findings.json
├── recommendations.json
├── pcb_review_summary.json
├── pcb_review.html
└── manifest.json
```

## AI review

The AI explains findings, suggests causes and improvements and summarizes the
review. It may not create footprints or nets, change design rules, lower
severity, mark findings PASS or modify the PCB. Output passes schema,
reference, net and evidence validation.

## CLI

```bash
phase1 pcb-review ./project.kicad_sch --pcb ./project.kicad_pcb --output analysis_output
```

## GUI

The PCB Review tab shows the review summary, findings with severity and
category filters, finding detail, KiCad DRC results and recommendations.

## Limitations

- Geometric and rule-based review only: not ERC/DRC sign-off, SI/EM simulation,
  thermal simulation or fabrication approval.
- Checks without data return NOT_VERIFIED.
- Impedance, crosstalk and junction temperature require simulation.
- The PCB file is never modified.
