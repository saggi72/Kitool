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

Two pads are never treated as connected because they are close. The analysis is
geometric: pads, track ends, vias and filled zones of one net are grouped with a
union-find, and two items join only when they touch. A net is routed when all
its pads fall in one group; otherwise each group boundary is an unconnected
item, so a net that is only partly routed still needs routing.

## Layer names

KiCad lets a user rename a copper layer (`top_copper`, `top_layer`, ...).
`GetLayerName` returns that user name, so the router would not recognise the
layer. The pcbnew bridge reports the canonical name from
`GetStandardLayerName` (`F.Cu`, `B.Cu`, ...) for tracks, zones, drawings and
pads, and the routing layer list comes from the board's own copper layers
instead of a hardcoded pair.

## Constraints

Electrical: track width, clearance, via size, edge clearance, layer
restriction. Geometrical: board boundary, copper keepout, routing keepout,
pads, tracks, vias, text and graphics on copper layers. Obstacle kinds stay
separate; own-net copper is not an obstacle.

Text and graphics on a copper layer are real copper, so a track must not run
over them. The bridge reports their bounding boxes, including text and graphics
inside footprints, and the grid blocks them like any other copper.

Every obstacle carries the clearance of its own net class and, for pads and
vias, the drill diameter. KiCad uses the larger of the two net class clearances,
so the grid inflation is `max(clearance_net, clearance_obstacle) + track_width/2
+ step/2*sqrt(2)`. The half diagonal covers a diagonal move, which reaches the
cell corner. Edge keepouts use `edge_clearance + track_width/2` the same way.

A pad sits on the layers the board reports for it: a through-hole pad on every
copper layer, an SMD pad only on its own layer. The obstacle is created per
layer, so an SMD pad does not block the other side.

## Priority

The score combines the net classification base (differential pair, high-speed,
clock, critical control, power, analog, communication, general digital), the
pad count and the track width. Power nets are not automatically above signal
nets.

## Pathfinding

A* on a uniform grid with eight directions, octile heuristic, straight and
diagonal move costs and a via cost for layer changes. The octile distance is
admissible for eight-direction movement, so the search expands fewer cells than
with the Manhattan distance. The search is deterministic and bounded by an
iteration limit that scales with the grid size (at least four times the number
of cells), so a dense board does not report a false failure. A diagonal move
never cuts a corner through a blocked cell. A stale heap entry is skipped, and
a deadline stops the search between expansions, not only between nets.

A via needs a drilled hole, so a layer change is only allowed at a point that
keeps hole-to-hole distance from every other hole: pads of every net, existing
vias and vias placed earlier in the run. The search takes a `via_allowed` check
and skips a layer change where it fails.

A through-hole pad sits on every copper layer, so the path may start and end on
any of them. Without this the search forces a needless via next to the pad,
which is what produced the hole-to-hole errors.

## Rip-up and retry

Nets that fail in the first pass are retried after every other net is routed.
The grid is rebuilt from the copper that is actually routed. The clearance is
never relaxed: it is a hard rule, not a cost, so a retry only changes the order
and the copper that is already there. A retry only counts when it succeeds; the
original failure stays in the report.

Copper of a failed net is not added to the obstacles: the export only writes
routed candidates, so that copper would not exist on the board while still
blocking later nets.

## Multi-pad nets

A net with more than two pads is connected as a spanning tree: starting from
one pad, the nearest unconnected pad is always connected to the set that is
already connected. A chain through the pads in list order can fail on a long
jump even when every pad has a short neighbour, which matters for power nets
with a dozen pads spread across the board. When the nearest pair fails, the
next nearest source for that target is tried before the target is dropped.

The grid is rebuilt for every net: copper of the net being routed is not an
obstacle for itself, while copper of every other net (including nets routed
earlier in the same run) is. A cell is blocked when its square overlaps an
obstacle, not only when its centre does, so a track cannot slip between two
cell centres through a small pad. The grid area covers the board outline and
every pad, because some boards place parts outside the Edge.Cuts outline. Edge
keepouts follow the real board outline with the design edge clearance.

## Track generation

Points are simplified (collinear points dropped) and snapped to 45-degree
directions with an intermediate elbow point; the final point is never moved, so
the track still lands on its pad. An elbow that would land on the start point
is skipped, so a repeated path point never becomes a zero-length track. Track
width always comes from the net class and is never reduced. Layer changes
produce vias with the net class via size and drill.

The path runs on grid points, so the first and last points can sit a fraction
of a step away from the pad centre. Extra segments connect the real pad centre
to the first and last grid points, so the track really lands on the pad and the
net is not reported dangling.

## Net classes

Every net is routed with its own net class: a power net uses the power width
and clearance, not the default signal values. The pcbnew bridge reports the net
to net class mapping next to the class definitions. The class definitions live
in the KiCad project file, so a board copied without its `.kicad_pro` falls back
to the default class.

## KiCad integration

`apply_routing` creates tracks and vias on a copy of the source PCB through
KiCad's pcbnew API in a subprocess. The source file is never modified. Only new
tracks and vias are added; existing objects are preserved. Copper zones are
refilled after the new copper is added, so the fill clears the new tracks. The
track payload goes through a temporary file because it can exceed the Windows
command-line limit.

Pad obstacles use the real copper bounding box from pcbnew, not `GetSize()`:
custom and rotated pads are larger than their nominal size.

## DRC validation

`validate_routing` runs `kicad-cli pcb drc` on the routed candidate. PASS is
only reported when DRC actually ran. Unconnected items or error-level
violations make the result FAIL.

A clean DRC does not mean the board is routed. When the router could not finish
every net, the status is INCOMPLETE instead of PASS, so a clean DRC with
unrouted nets is never reported as a pass.

When a baseline PCB is given, DRC also runs on a pcbnew round-trip copy of the
source board written next to the routed board. The status then reflects only
violations introduced by the routing; pre-existing violations are reported
separately as `baseline_violation_count`. The round-trip copy is required
because pcbnew re-saves the board (zone fill, UUIDs) and because footprint
library resolution depends on the directory, so comparing against the untouched
source file would report environment differences as routing errors.

Violations are matched by item UUID first: existing objects keep their UUIDs
across the board copy, so a violation whose items all existed on the baseline
board is pre-existing even when DRC pairs the items differently between runs.
A type-and-count comparison is only a fallback for violations without UUIDs.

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
phase1 route ./project.kicad_sch --pcb ./project.kicad_pcb --step 0.3 --time-limit 900
```

`--step` sets the routing grid step and `--time-limit` the routing time budget
in seconds. A finer step routes more nets but takes longer.

## GUI

The Routing tab shows the routing summary, candidates, failures and DRC
validation.

## Limitations

- Routing uses a uniform grid; fine-pitch parts may need a smaller step.
- Track ends can be reported as dangling when the grid step is coarser than
  the pad: the path stops at the nearest cell centre. These are warnings, not
  clearance or short errors.
- Impedance, crosstalk and differential pair matching are not verified.
- Power current capacity is not verified without current data.
- Rip-up/reroute and negotiated congestion are not implemented yet.
- The source PCB is never modified; the routed board is a separate file.
- DRC PASS is only reported when KiCad DRC actually ran.

## Real-board validation

The engine was run end to end on KiCad demo boards through the `route` CLI:

| Board | Nets routed | DRC (new violations) |
|---|---|---|
| interf_u | 110 (already routed) | PASS, 0 new |
| pic_programmer | already routed | PASS, 0 new |
| ecc83 | already routed | PASS, 0 new |
| stickhub | already routed | PASS, 0 new |
| sonde xilinx | already routed | PASS, 0 new |
| video | already routed | PASS, 0 new |
| multichannel (unrouted) | 9 of 20 | WARNING, 0 errors, 21 dangling warnings |

Boards that are already fully routed report 100% completion without adding
copper. On the unrouted multichannel board the engine routed 9 nets with no
short, clearance or edge violations; the remaining findings are dangling-track
warnings caused by the 1.0 mm grid step.
