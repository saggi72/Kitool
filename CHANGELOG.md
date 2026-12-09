# Changelog

All notable changes to the Phase 1 Circuit Intelligence Engine are documented here.
Format follows Keep a Changelog; versions use semantic versioning.

## [Unreleased]

### M20 — External schematics from GitHub (complete)
- New `tests/test_m20_external_schematics.py`: downloads six open-source
  KiCad schematics from GitHub and runs the pipeline on them.
  - `attiny85` (USB-Powered ATtiny85 Development Board): 18 parts, ERC 0
    errors, recognised as MCU + USB + LDO + LED.
  - `xor_gate` (XOR gate toy): 27 parts, ERC 0 errors.
  - `sensor` (BLE temperature/humidity sensor): 28 parts, ERC 0 errors,
    recognised as MCU + SENSOR + I2C + LDO + DEBUG.
  - `power_adapter` (BC-250 power adapter): 5 parts.
  - `micpre` (thatmicpre microphone pre-amplifier): 81 parts, recognised
    as SIGNAL_CONDITIONING with six RC filters and protection.
  - `ethersweep` (Ethernet stepper motor controller): 110 parts, 31
    topologies recognised (SPI, I2C, UART, clock, reset, current sensing,
    LDO, Ethernet PHY).
- The downloads are cached under the system temp directory, so the tests run
  offline after the first success; with no network and no cache they skip.
- New `docs/EXTERNAL_SCHEMATICS.md`: the sources, the GitHub API recipes,
  the GitLab API, the KiCad demos and templates, the results and the
  limitations (code search needs auth, EasyEDA renders with JavaScript,
  templates only hold connectors).

### M19 — Reference board analysis and placement matching (complete)
- New `tests/demo_circuits/analyze_reference_boards.py`: measures the KiCad
  demo projects as real-world placement references. For every demo with a
  schematic and a PCB it reports the component count, board size, mean
  distance between connected parts, the close pair ratio (connected pairs
  within 10 mm) and the connector distance from the board edge.
- Reference result: the 10-30 part boards (ecc83, interf_u, sonde xilinx)
  keep a mean close pair ratio of 0.078.
- New `tests/demo_circuits/compare_placement.py`: measures the same numbers
  on the demo boards and compares them with the reference.
- New `tests/demo_circuits/optimize_placement.py`: scores every placement
  variant on the close pair ratio. With the small gaps (2-3 mm) the demo
  boards reach 0.137, 0.222 and 0.393, above the reference mean.
- New `tests/demo_circuits/select_best_placement.py`: picks the variant that
  routes 100% with no new DRC violations and has the highest close ratio.
- New `tests/test_m19_reference_placement.py`: the metric functions on
  hand-built boards, the committed demo boards against the reference, and
  the analysis output files.
- New `docs/REFERENCE_BOARDS.md`: the sample circuit sources (EasyEDA,
  oshwhub, KiCad demos, GitHub), the metrics, the reference numbers and the
  before/after comparison.

### M18 — Track sizing and routing rules (complete)
- New `src/phase1/pcb/track_sizing.py`: real track sizing from the IPC
  standards, all pure functions.
  - IPC-2221B track width from current: I = k * dT^0.44 * A^0.725, solved
    for the width. External and inner layers, 0.5/1/2/3 oz copper, and an
    IPC-2152 safety factor option.
  - Via barrel capacity and the minimum drill for a current.
  - IPC-2221B table 6-1 voltage spacing with linear interpolation.
  - Six routing rules (RT-001..RT-006): current capacity, net class minimum,
    voltage spacing, via drill, length matching and board minimum width.
    A rule with missing data reports NOT_VERIFIED, never PASS.
- New `tests/test_m18_track_sizing.py`: 41 tests against the IPC-2221B
  worked values (1 A -> 0.30 mm, 2 A -> 0.78 mm, 3 A -> 1.37 mm on 1 oz
  external copper at 10 C rise), layer and copper weight scaling, via round
  trips, the spacing table and every routing rule.
- New `tests/demo_circuits/track_sizing_report.py`: calculates the width
  every demo net needs and compares it with the routed board. Writes
  `output/track_sizing/track_sizing.json` and `.md`.
- The demo boards now carry net classes in their `.kicad_pro` files: Power
  1.5 mm / 0.3 mm clearance for the 3 A nets, Signal 0.25 mm / 0.2 mm for
  the rest. The first sizing report showed the 3 A power nets were routed at
  0.2 mm, which only carries about 0.6 A.
- New `docs/TRACK_SIZING_RULES.md`: the formulas, the tables, the rules and
  the demo results.

### M17 — Placement rules and 100% routing (complete)
- New `tests/demo_circuits/placement_rules.py`: the placement rules as pure
  functions, so every rule is tested without KiCad.
  - R1 connectors first: connectors land on the board edge.
  - R2 signal flow: BFS from the connectors through signal nets (power nets
    skipped), so input parts come before output parts.
  - R3 decoupling adjacency: a capacitor across an IC's power pin and GND is
    placed next to that IC.
  - R4 signal cluster: parts sharing a non-power net with an IC are placed
    next to that IC.
  - R5 power chain: power parts follow the input-to-output chain.
  - R6 net clusters: parts joined by signal nets stay in one contiguous block.
- New `tests/test_m17_placement_rules.py`: 17 tests, one or more per rule,
  plus the real demo netlists.
- `generate_pcbs.py --variants` writes several layouts (gap and row length
  combinations); new `select_placement.py` routes each one with the project's
  own router and keeps the best. All three demo boards now route 100% of
  their nets with zero new DRC violations.
- New `plot_board.py`: plots a routed board to SVG with KiCad's own plotter.

### M17 — Demo PCBs and router pad fix (complete)
- New `tests/demo_circuits/generate_pcbs.py`: builds a PCB for each demo
  schematic inside KiCad's own Python interpreter. It exports the netlist,
  loads the real footprints from the KiCad footprint library, places them in
  rows (connectors first, then parts ordered by shared nets), assigns every
  pad its net and draws the board outline.
- The three demo boards pass KiCad DRC with zero rule violations.
  Auto-routing: power module 6/6 nets (100%), control module 8/8 (100%),
  signal module 7/8 (87.5%); all with zero new DRC violations.
- Router fix: pads that share a number inside one footprint (a TO-263 tab and
  its pad 3) are one electrical pin and are no longer routed as a pair.
- New `tests/test_m17_demo_pcbs.py`: 20 tests covering the committed boards
  (footprint count, pad nets, outline, DRC) and the router pad fix.

### M17 — Generated Demo Circuits (complete)
- New `tests/demo_circuits/generate_demos.py`: a deterministic generator that
  writes three real KiCad 10 schematics with embedded symbol definitions and
  label-based connectivity.
  - `power_module` — 12V → 5V 3A buck converter (LM2596S-5, SS34, 33uH,
    SMAJ15A TVS, 2A fuse, bulk and decoupling capacitors, status LED).
  - `control_module` — ATtiny85 controller (reset network, decoupling, status
    LED, BC817 relay driver with 1N4148 flyback diode).
  - `signal_module` — LM358 non-inverting amplifier (10k/100k gain network,
    input and output RC filters, 10pF compensation, second op-amp follower).
- All three schematics pass KiCad ERC with zero errors. Power nets use KiCad
  power symbols, `PWR_FLAG` marks the power sources and unused pins carry
  `no_connect` flags.
- New `tests/test_m17_demo_circuits.py`: 19 tests covering generation, netlist
  export, net membership, ERC (no errors), BOM contents and the M16 flow,
  including a full Phase 1 analysis run on a generated schematic.

### M16 — End-to-End KiCad Flow (complete)
- New `kicad_flow/` package: KiCad ERC integration, BOM export and a
  one-command schematic-to-routed-PCB chain.
- ERC: `kicad-cli sch erc --format json` runs read-only on the schematic.
  Violations are parsed with type, severity, description, sheet path and
  affected items, then mapped onto the Phase 1 finding contract
  (`ERC-<type>` rule IDs; error → ERROR/FAIL, warning → WARNING/WARNING,
  exclusion → INFO/INFO).
- BOM: `kicad-cli sch export bom` output is parsed into structured rows with
  expanded reference ranges, value, footprint, quantity, DNP flag and raw
  fields, plus component/quantity/DNP totals.
- Flow: ERC → BOM → analysis → auto-layout → auto-routing → open in KiCad.
  Every step records its own status; optional failures never abort the flow.
  ERC findings are merged into `validation_report.json`. The source schematic
  and PCB files are never modified.
- CLI: new `erc`, `bom` and `flow` commands. `phase1 erc` exits with code 2
  when ERC reports errors so it can gate CI. `phase1 flow --open` launches
  `pcbnew`/`eeschema` detached when the flow finishes.
- See `docs/M16_ARCHITECTURE.md`.

### M15 — PCB Intelligent Auto-Routing Engine (complete)
- New `pcb/autorouting/` package: routing data model, connectivity analysis,
  electrical/geometrical/layer constraints, priority scoring, uniform routing
  grid, A* pathfinding with layer transitions, track and via generation, KiCad
  track/via creation through pcbnew, KiCad DRC validation and a seven-file
  report.
- Connectivity never treats two pads as connected because they are close. The
  analysis is geometric: pads, track ends, vias and filled zones of one net are
  grouped with a union-find, and two items join only when they touch. A net is
  routed when all its pads fall in one group; a partly routed net still needs
  routing.
- Hard constraints are validity conditions: own-net copper is not an obstacle,
  keepouts always are, and track width always comes from the net class and is
  never reduced. Text and graphics on copper layers are obstacles too, because
  they are real copper, including text and graphics inside footprints.
- Layer names are canonical: the pcbnew bridge reports `F.Cu`/`B.Cu` from
  `GetStandardLayerName`, not the user name a board may set (`top_copper`,
  `top_layer`). Without this a user-renamed copper layer was skipped and every
  copper text obstacle was lost.
- A pad sits on the layers the board reports: a through-hole pad on every
  copper layer, an SMD pad only on its own layer.
- Priority combines the net classification base, pad count and track width;
  power nets are not automatically above signal nets.
- A* runs on a uniform grid with eight directions, the octile heuristic, a via
  cost for layer changes; the search is deterministic and iteration-bounded.
  Diagonal moves never cut a corner through a blocked cell. The iteration limit
  scales with the grid size, and a deadline stops the search between
  expansions.
- A through-hole pad accepts a path on any copper layer, so the search does not
  force a needless via next to the pad.
- Nets that fail in the first pass are retried after every other net is routed,
  with the grid rebuilt from the routed copper. The clearance is never relaxed:
  it is a hard rule, not a cost.
- A net with more than two pads is connected as a spanning tree: the nearest
  unconnected pad is always connected to the set that is already connected.
  When the nearest pair fails, the next nearest source for that target is tried
  before the target is dropped.
- Grid cells are inflated by `max(clearance_net, clearance_obstacle) +
  track_width/2 + step/2*sqrt(2)`, so a track that passes anywhere inside a
  cell, including a diagonal corner, cannot violate the clearance. Edge
  keepouts use `edge_clearance + track_width/2` the same way.
- The grid is rebuilt per net: own-net copper is not an obstacle, every other
  net's copper is, including nets routed earlier in the same run. Cells are
  blocked when their square overlaps an obstacle, not only their centre. The
  grid covers the board outline and every pad; edge keepouts follow the real
  outline with the design edge clearance.
- Track generation keeps the final point exactly on the pad and inserts a
  45-degree elbow instead of moving the endpoint. An elbow that would land on
  the start point is skipped, so a repeated path point never becomes a
  zero-length track. Extra segments connect the real pad centre to the first
  and last grid points, so the track lands on the pad.
- A via keeps hole-to-hole distance from every other hole: pads of every net,
  existing vias and vias placed earlier in the run.
- Every net is routed with its own net class: a power net uses the power width
  and clearance, not the default signal values. The pcbnew bridge reports the
  net to net class mapping next to the class definitions.
- KiCad export applies the routing to a copy of the source PCB through pcbnew;
  the source file is never modified and existing objects are preserved. Copper
  zones are refilled after the new copper is added, and the track payload goes
  through a temporary file to avoid the Windows command-line limit.
- Pad obstacles use the real copper bounding box from pcbnew, so custom and
  rotated pads are not underestimated.
- DRC PASS is only reported when `kicad-cli pcb drc` actually ran; unconnected
  items or error-level violations make the result FAIL. A clean DRC with
  unrouted nets is reported as INCOMPLETE, never PASS. With a baseline, DRC
  runs on a pcbnew round-trip copy of the source board next to the routed
  board, so only violations introduced by the routing affect the status;
  pre-existing violations are reported separately. Violations are matched by
  item UUID first, because existing objects keep their UUIDs across the board
  copy; a type-and-count comparison is only a fallback for violations without
  UUIDs.
- New `route` CLI command and a Routing tab in the GUI workspace. The command
  takes `--step` for the grid step and `--time-limit` for the routing time
  budget.
- New tests: `test_m15_autorouting.py`, `test_m15_bugfixes.py`.
- Documentation: `docs/M15_ARCHITECTURE.md`.
- Real-board validation: six KiCad demo boards pass DRC with no new violations;
  the unrouted multichannel board routes 9 nets with no short, clearance or
  edge errors.

### M14 — PCB Intelligent Auto-Layout Engine (complete)
- New `pcb/autolayout/` package: placement data model with a coordinate
  adapter, component role classification (18 roles), topology recognition,
  functional groups with mobility, functional zone allocation, connector
  placement, rectangle collision geometry, hard and soft constraints, initial
  placement, simulated annealing optimization, routing and thermal estimation,
  M13 feedback, candidate ranking, KiCad PCB export and a thirteen-file report.
- Coordinate adapter is the single place for KiCad nanometre conversion and
  rotation transforms.
- Connector placement returns the footprint centre and accounts for the
  courtyard swap at 90 degrees, so an edge connector stays inside the board.
- Group members are shelf-packed by their own courtyard size instead of a
  uniform grid sized to the largest part, so a group stays compact.
- New `layout_check` module: a deterministic quality gate that measures fill
  ratio, spread, overlaps, parts outside the board and estimated routing
  length. A layout with overlaps or parts outside the board is FAIL and is not
  exported. Footprints that exist on the PCB but not in the schematic are
  passed as fixed rectangles, so a placed part that lands on one fails the
  check.
- New `board_growth` module: when a layout cannot be made valid on the given
  outline, the board is grown step by step (10 mm, up to 5 steps). Growth only
  extends the right and bottom edges, so the origin stays fixed. A step is
  accepted only when the layout check passes and the solution has no hard
  violations; when no step passes, nothing is exported. The new outline is
  written to the exported PCB copy only.
- Connector placement tries every position along its preferred edge in small
  steps and falls back to the other edges when the edge is blocked, so a
  connector never lands on a footprint that is not being placed.
- Initial placement checks every position against the PCB-only footprints and
  the parts already placed in the same run, so two placed parts never share a
  position.
- Courtyard sizes are stored unrotated: the pcbnew bridge reports the local
  size next to the rotated bounding box, and the placement code applies the
  rotation itself. Using the rotated box rotated it twice and swapped the axes,
  which hid real overlaps.
- Courtyard centre offsets are stored too: a potentiometer courtyard includes
  the shaft, so its centre sits several millimetres from the footprint origin.
  The offset is rotated with the footprint. Without it the layout check
  measured the wrong rectangle and reported PASS while the exported board had
  overlapping courtyards.
- The best solution is exported to a PCB copy whenever an export path is given;
  M13 feedback runs on that copy only when requested.
- Roles come from circuit roles, functional blocks and structural predicates;
  a reference prefix alone is never enough.
- Hard constraints decide validity: a candidate with any hard violation is
  INVALID and never selected. Soft constraints are weighted costs.
- Simulated annealing accepts moves that reduce hard violations and rejects
  moves that keep or add them; the search is deterministic for a given seed.
- Routing cost uses Manhattan distance weighted by net class; thermal
  estimation reports power density and close heat sources. Impedance,
  crosstalk and junction temperature are never claimed.
- M13 feedback runs on the exported candidate; blocking findings make the
  candidate INVALID.
- KiCad export applies the placement to a copy of the source PCB through
  pcbnew; the source file is never modified and UUIDs, nets, pads, tracks,
  vias, zones and design rules are preserved.
- New `autolayout` CLI command and an Auto-Layout tab in the GUI workspace.
- New tests: `test_m14_autolayout.py` (37 tests).
- Documentation: `docs/M14_ARCHITECTURE.md`.

### M13 — PCB Design Rule & Layout Review Engine (complete)
- New `pcb/review/` package: PCB findings, data analyzer, KiCad DRC
  integration, connectivity, placement, functional zone, power, thermal,
  routing, DFM and signal integrity review modules, a unified engine, a
  controlled AI review and a fifteen-file report.
- pcbnew bridge extended to extract tracks, vias, copper zones, net classes and
  design settings (min track width, via size, drill, clearance, edge clearance).
- KiCad DRC integration runs `kicad-cli pcb drc --format json` and keeps the
  original KiCad type, severity and item descriptions; the PCB file is never
  modified.
- Connectivity review: pad-net assignment, schematic/PCB parity, routing
  presence (track, via or zone counts as connectivity) and zone fill.
- Placement review: board boundary, courtyard overlap, edge clearance and
  locked footprints with separate copper/courtyard/fab/silkscreen clearances.
- Functional zone review: zone assignment, critical group scatter, analog
  separation from switching power and connector edge proximity.
- Power review: track width vs net class, board minimum width, power net via
  counts, power path continuity and IPC-2221 current capacity when a current is
  provided.
- Thermal review: power density, heat source spacing and copper spreading;
  junction temperature is never claimed without a thermal model.
- Routing review: net length, via counts, layer changes and differential pair
  length matching; impedance is never claimed without a stackup.
- DFM review: board outline, minimum track width, via size, drill, annular ring
  and copper-to-edge clearance.
- Signal integrity review: long high-speed nets, clock via counts and ground
  return path; crosstalk is reported as NOT_VERIFIED.
- New `pcb-review` CLI command and a PCB Review tab in the GUI workspace.
- New tests: `test_m13_pcb_review.py` (37 tests).
- Documentation: `docs/M13_ARCHITECTURE.md`.

### M12 — PCB Layout Preparation Engine (complete)
- New `pcb/` package: pcbnew subprocess bridge, pure-Python S-expression
  parser, PCB project integration, component and footprint models, functional
  zones, component grouping, board geometry, placement constraints, routing
  requirements, placement priorities, validator, layout specification and AI
  layout assistant.
- pcbnew bridge runs KiCad's Python 3.11 interpreter through subprocess so the
  main venv stays on Python 3.12; the S-expression parser is the fallback.
- Schematic components are matched to PCB footprints by reference and by the
  schematic symbol UUID stored in the footprint path (94/94 on the StickHub
  demo).
- Ten functional zones with self-role priority over context roles; shared
  components are marked for review.
- Electrical, functional and critical placement groups including switching
  loops, crystal oscillators, decoupling, gate drive, CAN termination and
  feedback dividers.
- Hard and soft placement constraints; soft constraints are never promoted to
  hard without user approval.
- Net classification into eleven classes with routing priorities; track widths
  and clearances come from KiCad net classes or stay UNDEFINED.
- Placement priority engine with ten categories and evidence for every score.
- Preparation validator that blocks handoff on hard constraint conflicts.
- Unified layout specification with twelve output files in
  `<analysis>/pcb_layout/`.
- Controlled AI layout assistant with schema, reference, net, constraint and
  evidence validation.
- New `layout` CLI command and a PCB tab in the GUI workspace.
- New tests: `test_m12_pcb_parser.py`, `test_m12_layout.py`.
- Documentation: `docs/M12_ARCHITECTURE.md`.

### M11 — KiCad GUI Integration & Engineering Workspace (complete)
- New `gui/` package: PyQt6 desktop application with a service layer that is
  plain Python and testable headless.
- Services: AnalysisService, ReviewService, KnowledgeService, ReportService,
  SettingsService and LogService.
- Main window with menu bar, toolbar, project explorer dock, nine central
  tabs, properties dock, log dock and status bar.
- Panels: project explorer with search and context menu, component explorer,
  functional block explorer, connectivity explorer with power/signal
  classification, power tree and signal flow viewers, review dashboard with
  filters and review actions, AI assistant with context selector, datasheet
  browser with provenance, SVG schematic viewer with zoom and pan, properties
  panel and log panel.
- Background worker model with QThread, signals and cancellation; closing the
  window cancels and waits for a running worker.
- Validated JSON settings; the AI API key is never persisted.
- Structured logging with secret stripping and a log viewer.
- New `gui` CLI command.
- New tests: `test_m11_services.py`, `test_m11_gui.py`, `test_m11_window.py`
  (headless with pytest-qt).
- Documentation: `docs/M11_ARCHITECTURE.md`.

### M10 — AI Circuit Design Review Assistant (complete)
- New `review/` package: finding model with seventeen fields, transparent risk
  engine, passive value parser, and seven review modules (electrical, power,
  signal, protection, thermal, DFM, DFT).
- Electrical review: logic-level compatibility, ADC range, capacitor voltage
  rating, resistor/inductor/diode ratings. Missing datasheet data returns
  NEEDS_REVIEW.
- Power review: input fuse and TVS, DC-DC inductor/feedback/output capacitor,
  LDO dropout and output capacitor, power tree domains without a source.
- Signal review: MCU reset/clock/decoupling, CAN termination (resistor only),
  I2C pull-ups, SPI chip select, op-amp supply, signal nets without a driver.
- Protection review: ten groups including reverse polarity, overvoltage,
  overcurrent, ESD, inductive flyback, thermal, short circuit, surge,
  undervoltage and output protection.
- Thermal review: P = I^2*R, P = V*I, P = I^2*RDS(on),
  P = (VIN-VOUT)*IOUT and TJ = TA + P*RthJA with recorded assumptions.
- DFM review: connector footprints and roles, component footprints, library
  definitions, passive value parseability, BOM descriptions.
- DFT review: debug interface, reset accessibility, programming interface,
  measurement access and communication bus access.
- Finding and risk engine: CRITICAL/HIGH/MEDIUM/LOW/INFO severity,
  OPEN/CONFIRMED/REJECTED/WAIVED/FIXED/NEEDS_REVIEW status, risk escalation
  when no evidence is cited.
- Recommendation engine: REQUIRED_REVIEW/RECOMMENDED/OPTIONAL/INFORMATIONAL
  classes, human approval always required.
- AI design review with schema, reference, evidence and rule-conflict
  validation; AI cannot mark findings FIXED or WAIVED.
- Human review workflow with an append-only decision history; waivers require
  a reason; user-declared FIXED is distinct from a verified fix.
- New `review` CLI command and fifteen M10 output files in
  `<analysis>/review/` plus a fifteen-section HTML report.
- New tests: `test_m10_findings.py`, `test_m10_thermal.py`,
  `test_m10_review_modules.py`, `test_m10_ai_workflow.py`, `test_m10_e2e.py`.
- Documentation: `docs/M10_ARCHITECTURE.md`.

### M09 — Circuit Understanding & Engineering Knowledge Base (complete)
- New `knowledge/` package: evidence records with provenance, component
  knowledge with six provenance levels, circuit functions, twelve relationship
  kinds, datasheet integration, engineering rule engine, two-layer knowledge
  graph and SQLite knowledge storage with migrations.
- New `understanding/` package: 39 topology matchers across five domains with
  CONFIRMED/PARTIAL_MATCH status, operating principles with ten sections, and
  controlled AI reasoning with FACT/INFERENCE/HYPOTHESIS classification and
  evidence-ID validation.
- Datasheet integration: YAML/JSON component databases, parameters with value,
  unit, source and page, absolute maximum ratings kept separate from
  recommended operating conditions, conflict records for disagreeing sources.
- Engineering rules (`src/phase1/config/knowledge_rules.yaml`): CAN termination,
  decoupling, MCU reset pull-up, MCU supply, gate resistor, feedback divider,
  voltage divider, current sensing, capacitor voltage rating, op-amp supply.
  Rules with missing inputs return NOT_VERIFIED.
- Knowledge graph keeps the electrical layer (HAS_PIN, CONNECTED_TO) strictly
  separate from the engineering layer.
- SQLite knowledge base with schema version, migrations, upsert, unique keys,
  analysis history and JSON import/export.
- New `understand` CLI command with `--component-db`, `--user-db` and
  `--knowledge-rules` options.
- Twelve M09 output files in `<analysis>/understanding/` plus an HTML report
  with ten sections.
- New circuit helpers: comparator, relay, LED, current sense, half-bridge,
  H-bridge, SPI, I2C, LIN, RS485, Ethernet PHY, DAC and voltage divider.
- New tests: `test_m09_knowledge.py`, `test_m09_topology.py`,
  `test_m09_datasheet.py`, `test_m09_rules.py`, `test_m09_graph.py`,
  `test_m09_store.py`, `test_m09_ai_reasoning.py`, `test_m09_e2e.py`.
- Documentation: `docs/M09_ARCHITECTURE.md`.

### M08 — System Integration & End-to-End Validation (complete)
- New `orchestration/` package: staged pipeline runner with per-stage status
  (PENDING, RUNNING, COMPLETED, COMPLETED_WITH_WARNINGS, FAILED, SKIPPED),
  start/finish timestamps, duration, error and output key. Required stages
  (config, export, parse) abort on failure; optional stages are isolated.
- New `model/` package: unified circuit model (project, components,
  connectivity, functional blocks, validation) and cross-module consistency
  checks (CONS-001..CONS-006) plus conflict records.
- Waiver support: `src/phase1/config/waivers.yaml`, `validation/waiver.py`; waived
  findings keep evidence and no longer affect the overall status.
- Findings gain `rule_version`, `suggested_action`, `related_components` and
  `related_nets`; `validation_rules.yaml` gains versions and suggested actions.
- Structured output generator: `analysis_output/<project>/<analysis_id>/` with
  12 files including `components.json`, `functional_blocks.json`,
  `power_tree.json`, `signal_paths.json`, `conflicts.json` and
  `pipeline_log.json`. Power tree and signal paths report INSUFFICIENT_DATA
  with a reason when the data does not support them.
- HTML report expanded to the ten M08 sections plus pipeline log.
- CLI expanded to six commands: `analyze`, `validate`, `export`, `inspect`,
  `config`, `doctor`; `--waivers` and `--project-name` options added.
- `pipeline.py` is now a backward-compatible wrapper over the new runner; the
  legacy flat output layout is still produced.
- Removed dead code: `report.write_html`, `analysis.load_validation_severities`,
  `models.to_dict`.
- New tests: `test_m08_pipeline.py`, `test_m08_consistency.py`,
  `test_m08_cli.py`, `test_m08_e2e.py` (five boards, twelve failure scenarios,
  reproducibility).
- Documentation: `docs/M08_ARCHITECTURE.md`.

### KiCad 10 real-project validation (M01 extension)
- Validated against KiCad 10.0.7 and eight official demo projects, including
  industrial-scale boards (vme-wren: 1507 components / 1800 nets / 6811 pins
  in ~16 s; jetson-agx-thor-baseboard: 1123 components in ~8 s).
- Parse KiCad 10 `unconnected-(REF-PIN-PadN)` marker nets and separate them
  from electrical nets; pins on them are `UNCONNECTED` with
  `UNCONNECTED_NET_MARKER` basis instead of being reported `CONNECTED`.
- Parse the `+no_connect` suffix in netlist pin electrical types.
- Parse per-unit pin membership (`<comp><units><unit name=...>`) and report
  pins of unplaced units as `UNKNOWN` (`UNIT_NOT_PLACED`).
- New pin status bases: `UNCONNECTED_NET_MARKER`, `UNIT_NOT_PLACED`,
  `PLACED_PIN_ABSENT_FROM_NETS`.
- INP-005 now reports unconnected pins per component; INP-009/INP-014 ignore
  unconnected marker nets.
- Tightened circuit heuristics after real-board review: MCU detection excludes
  FPGA, memory, logic and connector parts; power nets are recognised from
  `power_in`/`power_out` pin types and `P\d+V` names; RC filters exclude power
  nets; decoupling capacitors map to POWER_DISTRIBUTION instead of MCU.

### M07 — Validation, Conflict Resolution and Reporting (complete)
- New `validation/` package: normalized findings, validation engine and
  conflict resolver.
- Findings carry rule ID, severity, subject, evidence, source and review
  status (PASS, FAIL, WARNING, INFO, NOT_VERIFIED, NEEDS_REVIEW, WAIVED,
  ACCEPTED, REJECTED).
- Validation engine loads `src/phase1/config/validation_rules.yaml`, applies configured
  severities, aggregates findings from every stage and computes the overall
  status (FAIL > WARNING > NEEDS_REVIEW > PASS).
- Conflict resolver implements the data priority order (netlist > library >
  Pin Logic > rule engine > AI > user review) and reports block assignment
  conflicts (CFL-001) and AI/netlist conflicts (CFL-002).
- New `reporting/` package: manifest builder (engine and module versions,
  KiCad version, AI provider/model, input and configuration hashes, timestamp,
  analysis status) and a full HTML report with blocks, insights, AI
  suggestions, findings and run metadata.
- Pipeline rewritten to use the validation engine and reporting package.
- End-to-end tests for all five representative boards, AI disabled/enabled,
  AI failure containment, Pin Logic integration and netlist immutability.

### M06 — Local AI Engine (complete)
- New `ai/` package: provider interface, Ollama, LM Studio, OpenAI-compatible
  and file providers, prompt builder, response parser, AI validator and engine
  orchestrator.
- Normalized prompt payload from parser/analyzer output; raw KiCad files are
  never sent to the model.
- Strict JSON schema validation for AI responses (components, confidence,
  evidence, uncertainties, requires_review, block notes, designer questions).
- Netlist validation of every suggestion: unknown components or pins are
  REJECTED; rule-engine conflicts, low confidence and self-declared review are
  NEEDS_REVIEW; consistent suggestions are ACCEPTED.
- Failure handling: disabled AI, unreachable endpoint, timeout, invalid JSON,
  schema violations and unexpected provider errors are contained; the rule
  engine result is always produced.
- New validation rules AI-001..AI-004 and `ai_analysis.json` output.
- CLI options `--ai-config` and `--no-ai`; manifest records AI provider, model
  and status.
- The `file` provider is the integration channel for analyses produced by an
  external local AI assistant; its content passes the same validation pipeline.

### M05 — Functional Block Analyzer (complete)
- New `blocks/` package: rule loading, component classifier and hierarchy
  builder.
- Configurable block hierarchy (`src/phase1/config/block_hierarchy.yaml`) with POWER,
  CONTROL, COMMUNICATION parents and sub-blocks (POWER_INPUT,
  INPUT_PROTECTION, DC_DC_CONVERTER, POWER_DISTRIBUTION, OUTPUT_CONNECTOR,
  MCU, CLOCK_RESET, DEBUG, CAN, LIN, UART, USB, RS485, ETHERNET, SENSOR,
  SIGNAL_CONDITIONING, ACTUATOR_DRIVER, PROTECTION, GROUND_REFERENCE,
  NEEDS_REVIEW).
- Components can have a primary block plus secondary blocks from multiple
  circuit roles; unclassifiable components go to NEEDS_REVIEW.
- Block records include component references, input/output/internal nets,
  cross-block dependencies, confidence, evidence and review status.
- Nested hierarchy tree output.
- New circuit roles: POWER_CAPACITOR, CONNECTOR, GATE_NETWORK.
- Fixed component analysis status logic so conclusive roles are SUGGESTED.

### M04 — Connectivity Graph Engine (complete)
- Graph now has component, pin, net and functional block nodes.
- Edge types: HAS_PIN, CONNECTED_TO, BELONGS_TO, POWERED_BY, DEPENDS_ON and
  SIGNAL_TO. Electrical edges come only from netlist evidence; functional
  edges come only from circuit analysis evidence and carry confidence and
  evidence.
- New `graph_analyzer.py`: net fanout, isolated components, connected component
  groups, signal path search, power distribution paths and feedback loops.
- New `graph_analysis.json` output.

### M03 — Circuit Analysis Engine (complete)
- New `circuit/` package: structural helpers, power analyzer, signal analyzer,
  relationship analyzer and topology orchestrator.
- Power analysis: power input connectors, fuses, TVS/ESD protection, reverse
  polarity candidates, buck/boost/LDO conversion, feedback dividers, power
  outputs and power distribution nets.
- Signal analysis: MCU, clock crystal, reset pull-up, boot pins, debug
  interface, decoupling capacitors, CAN/UART/USB/RS485/Ethernet interfaces,
  sensors, op-amp/ADC conditioning, RC filters, MOSFET/BJT/gate drivers and
  flyback diodes.
- Relationship analysis: DRIVES, CLOCKS, RESETS, FEEDBACK, SENSES, SIGNAL_TO
  and PROTECTS edges, each backed by a shared net and structural evidence.
- Component analysis output (`component_analysis.json`) with functional roles,
  primary role, evidence, confidence and SUGGESTED/NEEDS_REVIEW status.
- Identification uses pin names, electrical pin types, library IDs, values and
  connectivity; a component name alone is never treated as proof of function.
- New validation rules CIR-001 (component role needs review) and CIR-002
  (inconclusive circuit insight).
- Test fixtures corrected to electrically consistent topologies (TVS across
  VIN/GND, motor connector on the switched output).

### M02 — Pin Logic Engine (complete)
- Pin Logic moved to a package (`pin_logic/`) with schema, loader and validator.
- Versioned role schema (`PinRole`) with validation; unknown roles are rejected
  with a PIN-003 finding and never applied.
- Loader detects duplicate YAML mapping keys (PIN-005) instead of silently
  dropping them, and records provenance (path, SHA-256, load time).
- Cross-checks component references, pin numbers and entry structure
  (PIN-001, PIN-002).
- Detects `block_hint` conflicts with the rule-based classification (PIN-004);
  the conflict is recorded in component evidence.
- Pin Logic never modifies net assignment or pin connection status.
- Pin Logic provenance is written to `circuit_model.json` and `manifest.json`.

### M01 — KiCad Project Parser (complete)
- Parse `<libparts>` library pin definitions (number, name, electrical type, unit).
- Resolve pin connection status: `CONNECTED`, `UNCONNECTED`, `UNKNOWN` with a
  recorded basis (`NET_MEMBERSHIP`, `LIBPART_PIN_ABSENT_FROM_NETS`,
  `MULTI_UNIT_AMBIGUOUS`, `NO_LIBPART_DEFINITION`). Pins absent from the netlist
  are only reported `UNCONNECTED` when a complete single-unit library definition
  proves it; multi-unit parts stay `UNKNOWN`.
- Parse KiCad 7+ `<property name value>` entries, `<sheetpath>`, `<tstamps>`
  (component UUID) and `<unit>`.
- Detect duplicate component references instead of silently overwriting them.
- Detect net nodes that reference components absent from the netlist.
- Export netlists with an explicit `--format kicadxml`.
- New parser validation rules INP-006..INP-014 (missing libpart, pin absent from
  library, orphan net node, single-node net, pin on multiple nets, duplicate
  library pin, unknown pin status, incomplete pin definition, driven single-node
  net).
- Validation severities are now loaded from `src/phase1/config/validation_rules.yaml`
  instead of being hardcoded.
- Findings carry a `status` field (`NOT_VERIFIED` by default).
- Test fixtures for DC/DC converter, STM32 + CAN, analog sensor, MOSFET driver,
  mixed-signal board and parser edge cases.

## [0.1.0] — baseline
- Initial engine: KiCad netlist export/parse, Pin Logic YAML, name-based block
  classification, bipartite connectivity graph, validation findings and
  JSON/YAML/HTML reports.
