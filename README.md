# Phase 1 — Circuit Intelligence Engine

A standalone Python implementation of the first stage of a KiCad intelligent PCB workflow.

## Scope

- M01: Export KiCad schematic netlist with `kicad-cli`; parse KiCad XML netlist
  including library pin definitions, pin connection status
  (CONNECTED/UNCONNECTED/UNKNOWN), properties, sheet paths and component UUIDs.
- M02: Load optional Pin Logic YAML and cross-check it against actual netlist pins.
- M03: Analyze circuit topology from component structure, pin names, electrical
  pin types and net connectivity: power input/protection/conversion/feedback,
  MCU clock/reset/boot/debug/decoupling, communication (CAN/UART/USB/RS485/
  Ethernet), sensor conditioning (op-amp/ADC/RC filter) and actuator drivers
  (MOSFET/BJT/gate driver). Every conclusion carries evidence and an explicit
  SUGGESTED or NEEDS_REVIEW status.
- M04: Build a multi-type connectivity graph (component, pin, net and block
  nodes; HAS_PIN, CONNECTED_TO, BELONGS_TO, POWERED_BY, DEPENDS_ON and
  SIGNAL_TO edges) and analyze net fanout, isolated components, connected
  component groups, signal paths, power distribution paths and feedback loops.
- M05: Suggest functional blocks using a configurable hierarchy
  (`src/phase1/config/block_hierarchy.yaml`): POWER, CONTROL, COMMUNICATION and their
  sub-blocks. Components can have a primary block and secondary roles; each
  block record carries components, input/output/internal nets, dependencies,
  confidence, evidence and review status.
- M06: Optional local AI analysis through Ollama, LM Studio, any
  OpenAI-compatible endpoint, or a pre-computed analysis file. The AI receives
  a normalized payload (never raw KiCad files), must answer with schema-valid
  JSON, and every suggestion is validated against the netlist. AI can be
  disabled and the rule engine still runs unchanged.
- M07: Validate input consistency, resolve conflicts between Pin Logic, rule
  engine and AI, and generate machine-readable reports with a complete
  manifest (engine/module versions, KiCad version, AI provider/model, input
  and configuration hashes, analysis status).
- M08: Integrate every module into one staged pipeline with per-stage status,
  timing and error tracking; a unified circuit model; cross-module consistency
  checks; conflict records; waivers; structured output directories; and a
  six-command CLI (`analyze`, `validate`, `export`, `inspect`, `config`,
  `doctor`). See `docs/M08_ARCHITECTURE.md`.
- M09: Circuit understanding and engineering knowledge base: component
  knowledge with provenance, circuit functions, twelve relationship kinds,
  39 topology matchers with PARTIAL_MATCH, operating principles with ten
  sections, datasheet integration with conflict records, an engineering rule
  engine that returns NOT_VERIFIED when inputs are missing, a two-layer
  knowledge graph, SQLite knowledge storage and controlled AI reasoning with
  FACT/INFERENCE/HYPOTHESIS classification. See `docs/M09_ARCHITECTURE.md`.
- M10: AI circuit design review assistant: electrical, power, signal,
  protection, thermal, DFM and DFT review modules; a finding and risk engine
  with transparent risk levels; an engineering recommendation engine; a
  controlled AI review; and a human review workflow with an append-only
  decision history. See `docs/M10_ARCHITECTURE.md`.
- M11: KiCad GUI integration and engineering workspace: a PyQt6 desktop
  application with a project explorer, component/block/connectivity explorers,
  power tree and signal flow viewers, a review dashboard with review actions,
  an AI assistant panel, a datasheet browser, an SVG schematic viewer, a
  background worker model, validated settings and structured logging. See
  `docs/M11_ARCHITECTURE.md`.
- M12: PCB layout preparation engine: PCB project integration through KiCad's
  pcbnew API (subprocess) with a pure-Python S-expression fallback, PCB
  component and footprint models, functional placement zones, component
  grouping, board geometry, hard and soft placement constraints, routing
  requirement preparation, placement priorities, a preparation validator, a
  unified layout specification and a controlled AI layout assistant. See
  `docs/M12_ARCHITECTURE.md`.
- M13: PCB design rule and layout review engine: PCB data analysis (tracks,
  vias, zones, net classes, design settings), connectivity and net integrity,
  footprint and placement review, functional zone compliance, power and current
  path review, thermal layout review, routing quality, DFM, signal integrity
  risk, KiCad DRC integration, a unified review engine, a controlled AI review
  and a fifteen-file report. See `docs/M13_ARCHITECTURE.md`.
- M14: PCB intelligent auto-layout engine: unified placement data model with a
  coordinate adapter, component role classification, topology recognition,
  functional groups with mobility, functional zone allocation, connector
  placement, rectangle collision geometry, hard and soft constraints, initial
  placement, simulated annealing optimization, routing and thermal estimation,
  M13 feedback, candidate ranking and KiCad PCB export through pcbnew. See
  `docs/M14_ARCHITECTURE.md`.
- M15: PCB intelligent auto-routing engine: routing data model, connectivity
  analysis, electrical/geometrical/layer constraints, priority scoring, uniform
  routing grid, A* pathfinding with layer transitions, track and via
  generation, KiCad track/via creation through pcbnew, KiCad DRC validation and
  a seven-file report. See `docs/M15_ARCHITECTURE.md`.
- M16: End-to-end KiCad flow: KiCad ERC integration (`kicad-cli sch erc`) with
  findings merged into the validation report, BOM export
  (`kicad-cli sch export bom`) with CSV parsing, and a one-command
  schematic-to-routed-PCB chain (ERC, BOM, analysis, auto-layout,
  auto-routing) that can open the result in KiCad's editors. See
  `docs/M16_ARCHITECTURE.md`.
- M17: Generated demo circuits: three real KiCad 10 schematics (power module,
  control module, signal module) produced by a deterministic generator, with a
  test suite that drives them through netlist export, ERC, BOM and the M16
  flow. See `tests/demo_circuits/README.md`.
- M18: Track sizing and routing rules: IPC-2221B track width from current,
  via barrel capacity, IPC-2221B voltage spacing and six routing rules
  (RT-001..RT-006) that report NOT_VERIFIED instead of PASS when data is
  missing. See `docs/TRACK_SIZING_RULES.md`.
- M19: Reference board analysis and placement matching: the KiCad demo
  projects are measured as real-world placement references (close pair
  ratio, connector edge distance), and the demo placement is optimised to
  match or beat them. See `docs/REFERENCE_BOARDS.md`.
- M20: External schematics: the pipeline runs on open-source KiCad
  schematics downloaded from GitHub (ATtiny85 board, XOR gate toy, BLE
  sensor board, power adapter), with a cached test suite that skips when
  offline. See `docs/EXTERNAL_SCHEMATICS.md`.

The phase summary report is in `docs/reports/PHASE1_SUMMARY_REPORT.md`.

This version does **not** perform electrical simulation, ERC/DRC certification, EMI/EMC certification, or datasheet-based electrical verification. PCB placement and routing are produced as separate candidate files and validated with KiCad DRC; the source files are never modified.

## Pin connection status

Each pin gets a status with a recorded basis:

- `CONNECTED` — the pin appears in an exported electrical net (`NET_MEMBERSHIP`).
- `UNCONNECTED` — the pin is proven unconnected: KiCad 10 exports it on an
  `unconnected-(REF-PIN-PadN)` marker net (`UNCONNECTED_NET_MARKER`), or a
  complete single-unit library part omits it from all nets
  (`LIBPART_PIN_ABSENT_FROM_NETS`), or it belongs to a placed unit but is
  absent from all nets (`PLACED_PIN_ABSENT_FROM_NETS`).
- `UNKNOWN` — the source data cannot prove either state: a pin of a unit that
  is not placed (`UNIT_NOT_PLACED`), a multi-unit part without per-unit pin
  data (`MULTI_UNIT_AMBIGUOUS`), or a component without a library definition
  (`NO_LIBPART_DEFINITION`).

A pin that does not appear in the net list is never assumed unconnected unless
the library definition or KiCad's own unconnected markers prove it.

KiCad 10 netlist features handled:

- `unconnected-(REF-PIN-PadN)` marker nets are separated from electrical nets
  and never counted as connections.
- Pin electrical types with a `+no_connect` suffix are split into the base type
  and a `no_connect` flag.
- Per-unit pin membership (`<comp><units><unit name=...>`) is parsed, so pins
  of unplaced units are reported `UNKNOWN` instead of `UNCONNECTED`.

## Requirements

- Python 3.10+
- KiCad installed with `kicad-cli` available on PATH
- PyYAML

## Install

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -e .
```

## Run

```bash
phase1 analyze path/to/project.kicad_sch --output analysis_output
```

If `kicad-cli` is not on PATH:

```bash
phase1 analyze project.kicad_sch --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" --output analysis_output
```

Optional Pin Logic file:

```bash
phase1 analyze project.kicad_sch --pin-logic pin_logic.yaml --output analysis_output
```

Other commands:

```bash
phase1 gui                                 # desktop engineering workspace (M11)
phase1 layout project.kicad_sch --pcb project.kicad_pcb   # PCB layout prep (M12)
phase1 pcb-review project.kicad_sch --pcb project.kicad_pcb  # PCB review (M13)
phase1 autolayout project.kicad_sch --pcb project.kicad_pcb  # auto-layout (M14)
phase1 route project.kicad_sch --pcb project.kicad_pcb       # auto-routing (M15)
phase1 understand project.kicad_sch        # circuit understanding (M09)
phase1 review project.kicad_sch            # design review (M10)
phase1 validate project.kicad_sch          # validation only
phase1 erc project.kicad_sch               # KiCad ERC (M16)
phase1 bom project.kicad_sch               # BOM export (M16)
phase1 flow project.kicad_sch --pcb project.kicad_pcb --autolayout --route --open
                                           # full flow: ERC, BOM, analysis,
                                           # auto-layout, auto-routing, open in KiCad (M16)
phase1 export project.kicad_sch --format manifest.json
phase1 inspect project.kicad_sch           # parser-level summary
phase1 config                              # check configuration files
phase1 doctor                              # check environment and dependencies
```

## Output

Structured output (M08):

```
analysis_output/<project_name>/<timestamp>_<config_hash8>/
├── circuit_model.json       unified circuit model
├── components.json          component inventory
├── connectivity_graph.json  multi-type graph
├── functional_blocks.json   block hierarchy
├── power_tree.json          power distribution (or INSUFFICIENT_DATA)
├── signal_paths.json        signal relationships (or INSUFFICIENT_DATA)
├── validation_report.json   findings with severity, rule version and status
├── ai_analysis.json         local AI status and validated suggestions
├── conflicts.json           conflict records for human review
├── pipeline_log.json        per-stage status, timing and errors
├── manifest.json            versions, hashes, analysis status
└── analysis_report.html     human-readable report
```

The legacy flat layout is still produced by `phase1.pipeline.analyze()` for
backward compatibility.

## Pin Logic YAML format

```yaml
schema_version: 1
components:
  U1:
    description: Main microcontroller
    block_hint: MCU
    pins:
      "1":
        role: POWER_IN
        domain: 3V3
      "2":
        role: DIGITAL_OUTPUT
        signal: CAN_TX
  J1:
    block_hint: CONNECTOR
    pins:
      "1":
        role: POWER_IN
        domain: VIN
```

Pin numbers are matched against the exported KiCad netlist. A Pin Logic entry never changes the actual net assignment.

Supported pin roles: `POWER_IN`, `POWER_OUT`, `GROUND`, `DIGITAL_INPUT`,
`DIGITAL_OUTPUT`, `DIGITAL_BIDIR`, `ANALOG_INPUT`, `ANALOG_OUTPUT`,
`ANALOG_BIDIR`, `BUS_IO`, `CLOCK`, `RESET`, `BOOT`, `DEBUG`, `PASSIVE`,
`NO_CONNECT`, `UNKNOWN`.

Pin Logic validation (rules PIN-001..PIN-005):

- PIN-001: entry references a component or pin absent from the netlist.
- PIN-002: entry has an invalid structure.
- PIN-003: role is not in the supported role list.
- PIN-004: `block_hint` conflicts with the rule-based classification.
- PIN-005: YAML contains a duplicate mapping key.

The loader records provenance (path, SHA-256, load time) for the manifest.

## Local AI (optional)

The engine works fully without AI. To enable local AI analysis, edit
`src/phase1/config/ai.yaml`:

```yaml
local_ai:
  enabled: true
  provider: ollama          # ollama | lmstudio | openai_compat | file
  endpoint: http://localhost:11434
  model: qwen2.5:7b
  temperature: 0.1
  timeout: 120
  max_retries: 2
  analysis_mode: hybrid
```

Run with a custom AI config or disable AI explicitly:

```bash
phase1 analyze project.kicad_sch --ai-config my_ai.yaml --out build
phase1 analyze project.kicad_sch --no-ai --out build
```

The `file` provider loads a pre-computed analysis JSON from `file_path`
instead of calling a runtime. It goes through the same schema and netlist
validation as a live model.

AI rules:

- The AI receives a normalized payload (components, pins, nets, insights,
  relationships, blocks), never raw KiCad files.
- Responses must be a single JSON object matching the documented schema.
- Suggestions referencing unknown components or pins are rejected.
- Suggestions that conflict with the rule engine are marked NEEDS_REVIEW.
- AI never changes net assignment, pin status or rule-engine conclusions.
- AI failure (offline, timeout, invalid JSON) never aborts the analysis.

## Important limitations

- Netlist output depends on KiCad's own parser and project/library resolution.
- This implementation uses deterministic heuristics, not an AI model.
- Functional block assignments are suggestions. Ambiguous components remain `NEEDS_REVIEW`.
- A net name such as `GND` is a naming hint, not proof of a valid ground plane or return path.
- Electrical safety, current capacity, impedance, thermal limits and EMC require additional design data and dedicated analyses.
