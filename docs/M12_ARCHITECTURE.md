# M12 — PCB Layout Preparation Engine

## Architecture

```
pcb/
├── pcbnew_bridge.py    KiCad pcbnew via subprocess (exact geometry)
├── pcb_parser.py       pure-Python S-expression fallback (sexpdata)
├── project.py          schematic-first and existing-PCB integration
├── component_model.py  PCB component and footprint models
├── zones.py            functional placement zones
├── grouping.py         electrical, functional and critical groups
├── board.py            board geometry and connector placement
├── constraints.py      hard and soft placement constraints
├── routing.py          net classification and routing requirements
├── priority.py         placement priority engine
├── validator.py        placement preparation validator
├── specification.py    unified layout specification export
├── ai_assistant.py     controlled local AI layout assistant
└── engine.py           orchestrator
```

## PCB data sources

Two parsers are available:

| Parser | When | Data |
|---|---|---|
| `pcbnew_bridge` | KiCad installed | Exact courtyard, fab and pad geometry |
| `pcb_parser` | Fallback | Footprints, pads, nets, board outline |

KiCad's `pcbnew` module only runs inside KiCad's own Python 3.11 interpreter,
so the bridge runs a small script through that interpreter and reads JSON back.
The main venv stays on Python 3.12.

Schematic components are matched to PCB footprints by reference and by the
schematic symbol UUID stored in the footprint path. On the StickHub demo all
94 components match.

## Component model

Each PCB component carries identification, physical, electrical and placement
properties. Every attribute has a value, unit, source and verification status.
Missing footprint geometry is marked `NEEDS_REVIEW`; nothing is inferred from a
part name.

## Functional zones

Ten default zones: power input, power conversion, power distribution, MCU
control, communication, analog/sensor, driver/actuator, protection,
debug/programming and connector/interface.

A component gets one primary zone from its functional blocks and circuit roles.
Self roles (MCU, power conversion, communication) outrank context roles such as
decoupling. Components with several zones are marked `SHARED_COMPONENT`.

## Component grouping

| Group type | Example |
|---|---|
| `ELECTRICAL` | IC and decoupling capacitors, gate driver and FET |
| `FUNCTIONAL` | One functional block |
| `CRITICAL_PLACEMENT` | Switching power loop, crystal oscillator |

Groups are never created from a shared reference prefix alone.

## Board geometry

Board width, height, origin, thickness, copper layers, edge clearance and
connector placements. Connector edges stay `UNDEFINED` until mechanical data is
provided.

## Constraints

Hard constraints: board boundary, keepout, overlap, locked, fixed position,
allowed side, allowed orientation, mounting clearance, connector mechanical and
user restrictions.

Soft constraints: proximity, connector proximity, functional grouping, power
path, signal path, analog separation, zone crossing, routing favour, thermal
and density.

A soft constraint is never promoted to hard without user approval.

## Routing preparation

Nets are classified as power, ground, analog, digital, clock, communication,
high-current, differential, sensitive, switching or general. Routing priority
follows the classification. Track width and clearance come from KiCad net
classes; without them they are `UNDEFINED`.

## Placement priority

Ten categories from mechanical and connectors down to general passives. The
score combines the category base, connectivity centrality and footprint
availability. Every score carries evidence.

## Validation

Checks component integrity (missing footprint, pad/net mismatch, duplicates),
zone integrity (no zone, shared zones), constraint integrity (hard violations,
components outside the board) and electrical preparation (undefined track
widths, differential pairs needing review).

A hard constraint conflict blocks the handoff to an auto-placement engine.

## Layout specification

```
analysis_output/<project>/<analysis_id>/pcb_layout/
├── pcb_component_model.json
├── footprint_inventory.json
├── functional_zones.json
├── component_groups.json
├── board_geometry.json
├── placement_constraints.json
├── routing_constraints.json
├── placement_priorities.json
├── electrical_net_classes.json
├── layout_validation.json
├── layout_specification.json
└── manifest.json
```

The specification is versioned, deterministic and independent of the GUI.

## AI layout assistant

The AI may suggest zones, groupings, constraint explanations and placement
order. It may not create footprints or nets, change board geometry, remove hard
constraints, move locked components or override user configuration. Output
passes schema, reference, net, constraint and evidence validation. Without AI
the rule-based preparation still runs.

## CLI

```bash
phase1 layout ./project.kicad_sch --pcb ./project.kicad_pcb --output analysis_output
phase1 layout ./project.kicad_sch --output analysis_output   # schematic-first
```

## GUI

The PCB tab shows board overview, placement preparation, functional zones,
constraints, routing preparation and validation.

## Limitations

- Auto-placement and auto-routing are not implemented in M12.
- Connector orientation requires mechanical data.
- Track widths and impedances are only reported when a source provides them.
- The S-expression fallback does not compute courtyard geometry.
