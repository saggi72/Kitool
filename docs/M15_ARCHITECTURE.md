# M15 — PCB Intelligent Auto-Routing Engine

## Architecture

```
pcb/autorouting/
├── models.py         routing data model (nets, pads, segments, vias, results)
├── connectivity.py   unconnected pad pairs per net
├── constraints.py    electrical, geometrical and layer constraints
├── priority.py       routing priority score with breakdown
├── grid.py           uniform routing grid with obstacle inflation
├── pathfinding.py    A* with layer transitions
├── track_gen.py      track segments and vias from a path
├── kicad_adapter.py  track/via creation through pcbnew
├── drc.py            KiCad DRC validation
├── engine.py         orchestrator
└── report.py         seven output files plus HTML report
```

## Routing flow

1. Build nets from the PCB analysis model (unconnected-marker nets excluded).
2. Analyze connectivity: a net covered by tracks, vias or a filled zone is
   already routed.
3. Rank the nets that still need routing by priority score.
4. Build a routing grid and mark blocked cells from pads, tracks, vias and
   keepouts.
5. Route each net with A* through its pads in proximity order.
6. Generate track segments and vias from the path.
7. Optionally apply the result to a PCB copy and validate it with KiCad DRC.

## Data model

| Entity | Content |
|---|---|
| `RoutingNet` | name, net class, track width, clearance, via size, pads, priority |
| `RoutingPad` | reference, number, net, position, size, layer |
| `RoutingObstacle` | kind, rectangle, layer, net, reference |
| `RoutingSegment` | net, layer, start, end, width, length |
| `RoutingVia` | net, position, diameter, drill, layer pair |
| `RoutingCandidate` | net, status, segments, vias, cost, reason |
| `RoutingResult` | routed/unrouted nets, length, vias, completion, elapsed |

## Connectivity

Two pads are never treated as connected because they are close. A net is
routed when existing tracks, vias or a filled copper zone cover it. Otherwise
the pads are chained by proximity and each pair becomes an unconnected item.

## Constraints

Electrical: track width, clearance, via size, edge clearance, layer
restriction. Geometrical: board boundary, copper keepout, routing keepout,
pads, tracks, vias. Obstacle kinds stay separate; own-net copper is not an
obstacle.

## Priority

The score combines the net classification base (differential pair, high-speed,
clock, critical control, power, analog, communication, general digital), the
pad count and the track width. Power nets are not automatically above signal
nets.

## Pathfinding

A* on a uniform grid with eight directions, Manhattan heuristic, straight and
diagonal move costs, a via cost for layer changes and a bend cost. The search
is deterministic and bounded by an iteration limit.

## Track generation

Points are simplified (collinear points dropped) and snapped to 45-degree
directions. Track width always comes from the net class and is never reduced.
Layer changes produce vias with the net class via size and drill.

## KiCad integration

`apply_routing` creates tracks and vias on a copy of the source PCB through
KiCad's pcbnew API in a subprocess. The source file is never modified. Only new
tracks and vias are added; existing objects are preserved.

## DRC validation

`validate_routing` runs `kicad-cli pcb drc` on the routed candidate. PASS is
only reported when DRC actually ran. Unconnected items or error-level
violations make the result FAIL.

When a baseline PCB is given, DRC also runs on a pcbnew round-trip copy of the
source board written next to the routed board. The status then reflects only
violations introduced by the routing; pre-existing violations are reported
separately as `baseline_violation_count`. The round-trip copy is required
because pcbnew re-saves the board (zone fill, UUIDs) and because footprint
library resolution depends on the directory, so comparing against the untouched
source file would report environment differences as routing errors.

## Output

```
analysis_output/<project>/<analysis_id>/autorouting/
├── routing_result.json
├── routing_statistics.json
├── routing_failures.json
├── routing_quality_report.json
├── routing_validation_report.json
├── routing_manifest.json
└── routing_report.html
```

## CLI

```bash
phase1 route ./project.kicad_sch --pcb ./project.kicad_pcb --step 1.0 --max-nets 10
```

## GUI

The Routing tab shows the routing summary, candidates, failures and DRC
validation.

## Limitations

- Routing uses a uniform grid; fine-pitch parts may need a smaller step.
- Impedance, crosstalk and differential pair matching are not verified.
- Power current capacity is not verified without current data.
- Rip-up/reroute and negotiated congestion are not implemented yet.
- The source PCB is never modified; the routed board is a separate file.
- DRC PASS is only reported when KiCad DRC actually ran.
