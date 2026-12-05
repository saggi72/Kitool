# M08 — System Integration & End-to-End Validation

## Architecture

```
KiCad Schematic
  -> export (kicad-cli, kicadxml)
  -> parse (libparts, pin status, units)
  -> pin_logic (roles, block hints, conflicts)
  -> classify (rule-based block hints)
  -> topology (power/signal/relationship analyzers)
  -> blocks (hierarchical functional blocks)
  -> ai (optional local AI, validated)
  -> validation (findings, conflicts, waivers)
  -> graph (multi-type connectivity graph)
  -> consistency (cross-module reference checks)
  -> unified_model (one normalized document)
  -> report (12 output files + HTML)
```

Every stage is tracked by `orchestration.PipelineRunner` with status
`PENDING`, `RUNNING`, `COMPLETED`, `COMPLETED_WITH_WARNINGS`, `FAILED` or
`SKIPPED`, plus start/finish timestamps, duration, error and output key.

## Stage isolation

- `config`, `export` and `parse` are required: a failure aborts the run.
- All other stages are optional: a failure marks the pipeline
  `COMPLETED_WITH_WARNINGS` and independent stages still run.
- AI failures never abort the pipeline; the rule engine result is always
  produced.

## Unified Circuit Model

`circuit_model.json` contains:

| Section | Content |
|---|---|
| `project` | name, KiCad version, schematic path and SHA-256, project UUID, timestamp, parser/engine version |
| `components` | reference, value, footprint, library ID, datasheet, properties, pins (type, net, status, basis, logic), functional roles, block membership |
| `connectivity` | nets, relationships, power relationships, signal relationships, unconnected pins, unknown pins |
| `functional_blocks` | block ID, name, parent, components, input/output/internal nets, dependencies, confidence, evidence, review status |
| `validation` | rule ID, rule version, severity, status, evidence, related components/nets, suggested action, waiver |

No connectivity is created without parser evidence. Undetermined data stays
`UNKNOWN` or `NOT_VERIFIED`.

## Data consistency (CONS rules)

| Rule | Check |
|---|---|
| CONS-001 | Functional block components exist in the parser output |
| CONS-002 | Graph pin nodes exist in the component model |
| CONS-003 | Graph net nodes exist in the netlist |
| CONS-004 | Non-rejected AI suggestions reference existing components |
| CONS-005 | Every finding rule ID is defined in `validation_rules.yaml` |
| CONS-006 | Graph pin status matches the component model (no silent promotion) |

Conflicts are recorded in `conflicts.json` and never auto-resolved by
overwriting source data.

## Output layout

```
analysis_output/
└── <project_name>/
    └── <timestamp>_<config_hash8>/
        ├── circuit_model.json
        ├── components.json
        ├── connectivity_graph.json
        ├── functional_blocks.json
        ├── power_tree.json
        ├── signal_paths.json
        ├── validation_report.json
        ├── ai_analysis.json
        ├── conflicts.json
        ├── pipeline_log.json
        ├── manifest.json
        └── analysis_report.html
```

`power_tree.json` and `signal_paths.json` record `INSUFFICIENT_DATA` with a
reason when the data does not support them.

## CLI

```bash
phase1 analyze ./project --output ./analysis_output
phase1 analyze ./project --no-ai
phase1 analyze ./project --waivers waivers.yaml
phase1 validate ./project
phase1 export ./project --format manifest.json
phase1 inspect ./project
phase1 config
phase1 doctor
```

## Waivers

```yaml
schema_version: 1
waivers:
  - rule_id: INP-002
    subject: TP1          # optional; empty applies to every subject
    reason: "Test point intentionally has no footprint."
    approved_by: "design lead"
    date: "2026-12-05"
```

Waived findings keep their evidence and gain a `waiver` record. They no longer
affect the overall analysis status.

## Reproducibility

Deterministic outputs (`components.json`, `connectivity_graph.json`,
`functional_blocks.json`, `validation_report.json`) are identical across runs
with the same schematic and configuration. Timestamps, analysis IDs and AI
results are excluded from that guarantee.

## Performance (vme-wren, 1507 components / 1800 nets)

| Stage | Duration |
|---|---|
| export (kicad-cli) | 8.4 s |
| parse | 2.3 s |
| topology | 0.8 s |
| blocks | 0.7 s |
| graph | 0.9 s |
| validation | 0.03 s |
| consistency | 0.02 s |
| unified model | 0.05 s |
| **total** | **~15 s** |

## Limitations

- Structural analysis only: not ERC/DRC, simulation, safety or EMC.
- Pin status is limited by the data KiCad exports.
- AI suggestions are never treated as verified engineering results.
- `power_tree.json` and `signal_paths.json` are heuristic and evidence-based.
