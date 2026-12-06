# M14 — PCB Intelligent Auto-Layout Engine

## Architecture

```
pcb/autolayout/
├── models.py       placement data model and coordinate adapter
├── roles.py        component role classification (18 roles)
├── topology.py     power/control/communication/driver topology recognition
├── groups.py       functional placement groups with mobility
├── zones.py        functional zone allocation (grid)
├── connectors.py   connector placement on board edges
├── geometry.py     rectangle collision, rotation, clearance
├── constraints.py  hard and soft constraint evaluation
├── initial.py      initial placement (connectors, groups, shelf-packed members)
├── optimizer.py    simulated annealing over position and rotation
├── layout_check.py layout quality gate before routing
├── routing.py      routing-aware estimation (Manhattan, congestion)
├── power.py        power path and thermal estimation
├── feedback.py     M13 review feedback
├── ranking.py      candidate comparison and ranking
├── export.py       KiCad PCB export through pcbnew
├── engine.py       orchestrator
└── report.py       thirteen output files plus HTML report
```

## Hybrid architecture

| Layer | Responsibility |
|---|---|
| Rule-based | Board boundary, keepout, overlap, locked, fixed, side, rotation |
| Topology-aware | Buck/boost/LDO, CAN, clock, gate drive recognition |
| Functional groups | Power, control, communication, analog, driver groups |
| Optimization | Simulated annealing over position and rotation |
| Routing-aware | Manhattan distance, congestion, critical net detour |
| Power/thermal | Power path dispersion, heat source spacing |
| M13 feedback | Independent review of the exported candidate |

## Coordinate system

All domain coordinates are millimetres in the KiCad board frame. Rotation is
degrees counter-clockwise as seen from the front side. `CoordinateAdapter` is
the single place for conversion between KiCad internal units (nanometres) and
domain millimetres, and for rotation transforms.

## Component roles

18 roles: power input, power protection, power conversion, power distribution,
MCU, clock, reset, communication, analog frontend, sensor interface, gate
driver, actuator driver, connector, debug, programming, passive, test point and
unknown. Roles come from circuit roles, functional blocks and structural
predicates; a reference prefix alone is never enough.

## Functional groups

Groups are built from roles: power input, protection, DC-DC, power
distribution, MCU core, clock, reset, communication, analog chain, sensor,
driver, actuator, debug and connector. Each group has an anchor, critical
components, critical nets, mobility (RIGID, SEMI_RIGID, FLEXIBLE) and priority.

## Functional zones

Twelve zones: power input, power protection, power conversion, power
distribution, central MCU, control, communication, analog sensor, driver
actuator, debug programming, connector interface and custom. The board is
divided into a grid whose cell count covers every needed zone.

## Constraints

Hard constraints decide validity: board boundary, keepout, overlap, locked,
fixed position, allowed side, allowed rotation. A candidate with any hard
violation is INVALID and never selected.

Soft constraints are weighted costs: group dispersion, zone compliance,
connectivity, routing, thermal, density, orientation and manufacturing.

## Optimization

Simulated annealing over movable components. Moves that reduce hard violations
are always accepted; moves that keep or add hard violations are rejected. The
search is deterministic for a given seed and bounded by iterations and a time
limit. The result never claims a global optimum.

## Routing and thermal estimation

Routing cost uses Manhattan distance between connected pins weighted by net
class, plus a congestion estimate. Thermal estimation reports power component
density and close heat sources. Impedance, crosstalk and junction temperature
are never claimed.

## M13 feedback

After export, the M13 PCB review runs on the candidate. Findings in
connectivity, placement, DFM and DRC that fail are blocking and make the
candidate INVALID. M13 stays an independent reviewer.

## KiCad export

`export_solution` applies the placement to a copy of the source PCB through
KiCad's pcbnew API in a subprocess. Only position, rotation and layer change;
UUIDs, nets, pads, tracks, vias, zones, board setup and design rules are
preserved. The source file is never modified.

## Output

```
analysis_output/<project>/<analysis_id>/autolayout/
├── placement_components.json
├── placement_groups.json
├── functional_zones.json
├── initial_placement.json
├── optimization_result.json
├── placement_solution.json
├── candidate_ranking.json
├── routing_estimation.json
├── thermal_estimation.json
├── export_validation.json
├── autolayout_summary.json
├── autolayout_report.html
└── manifest.json
```

## CLI

```bash
phase1 autolayout ./project.kicad_sch --pcb ./project.kicad_pcb --iterations 2000 --seed 42
```

## GUI

The Auto-Layout tab shows the optimization summary, groups, zones, ranking and
routing/thermal estimates.

## Initial placement

Connectors go on their edges, groups go inside their zones, and group members
are shelf-packed: sorted largest first, packed into rows that are as wide as the
widest member, and each component keeps its own width. A small part never
reserves a large part's footprint, so a group stays compact instead of being
spread over a uniform large grid. Offsets are returned in the caller's member
order.

## Layout quality check

`check_layout` runs after optimization and before export. It measures the
placement and decides whether it may be routed:

| Measurement | Meaning |
|---|---|
| `fill_ratio` | component courtyard area / board area |
| `spread_ratio` | mean distance from the board centre / board diagonal |
| `overlap_count` | overlapping courtyard pairs |
| `outside_count` | courtyards leaving the board outline |
| `estimated_routing_mm` | Manhattan length between consecutive net pads |

A layout with any overlap or any part outside the board is FAIL and is not
exported. A dense or spread layout is WARNING and is reported. The check never
claims electrical quality; it only measures geometry.

## Limitations

- Placement optimization is heuristic; it does not claim a global optimum.
- Routing, impedance, crosstalk and junction temperature are estimated or not
  verified.
- The initial placement can leave hard violations on dense boards; the
  optimizer reduces them but may not reach zero within the iteration limit.
- A board whose component courtyards cover more than about 60% of its area may
  have no valid placement; the engine reports INVALID instead of forcing one.
- Only components present in the schematic are placed. Footprints that exist on
  the PCB but not in the schematic (for example the other channels of a
  multi-channel demo board) keep their original position and are reported in
  the placement component list as absent. The engine never invents components.
- The source PCB is never modified; the optimized board is a separate file.
- Hard constraint violations make a candidate INVALID and it is never selected.
