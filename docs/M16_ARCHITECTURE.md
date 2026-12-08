# M16 — End-to-End KiCad Flow

M16 connects the Phase 1 engine to KiCad's own tools so one command can take a
schematic through ERC, BOM export, analysis, auto-layout and auto-routing.

## Modules

| Module | Purpose |
|---|---|
| `kicad_flow/erc.py` | Run `kicad-cli sch erc --format json`, parse the report, convert violations into Phase 1 findings |
| `kicad_flow/bom.py` | Run `kicad-cli sch export bom`, parse the CSV into structured rows |
| `kicad_flow/flow.py` | Orchestrate ERC → BOM → analysis → auto-layout → auto-routing → open in KiCad |

## ERC

`run_kicad_erc(schematic, kicad_cli=None)` runs KiCad's Electrical Rules Check
on the schematic read-only and returns an `ERCReport`:

- `violations` — one `ERCViolation` per ERC entry, with type, severity,
  description, sheet path and the affected items (description, position, UUID).
- `error_count`, `warning_count`, `exclusion_count` — severity totals.
- `ignored_checks` — the ERC checks KiCad skipped for this project.

`erc_to_findings(report)` maps every violation onto the Phase 1 finding
contract:

| ERC severity | Finding severity | Finding status |
|---|---|---|
| `error` | `ERROR` | `FAIL` |
| `warning` | `WARNING` | `WARNING` |
| `exclusion` | `INFO` | `INFO` |

Rule IDs are `ERC-<type>` (for example `ERC-power_pin_not_driven`), so ERC
results never collide with the rule-engine IDs.

## BOM

`run_kicad_bom(schematic, kicad_cli=None, fields=None, group_by=None,
exclude_dnp=False)` runs KiCad's BOM exporter and parses the CSV:

- `BOMRow` — references (ranges such as `R1-R4` are expanded), value,
  footprint, quantity, DNP flag and every raw CSV field.
- `BOMReport` — rows plus totals: component count, quantity sum, DNP count and
  the original CSV text.

The default field set matches KiCad's own BOM dialog:
`Reference, Value, Footprint, QUANTITY, DNP`.

## Flow

`run_flow(...)` runs the steps in order. Every step records its own status
(`COMPLETED`, `FAILED`, `SKIPPED`); a failure in an optional step never aborts
the flow.

1. **erc** — KiCad ERC; the report is written to `erc_report.json`.
2. **bom** — BOM export; the CSV is written to `bom.csv`.
3. **analysis** — the Phase 1 pipeline (M01–M10). ERC findings are merged into
   `validation_report.json` and the ERC report is embedded under `erc`.
   This step is required: if it fails the flow stops.
4. **autolayout** — M14 auto-layout on the PCB; the placed board is written to
   `optimized_board.kicad_pcb`. Skipped when no `.kicad_pcb` is given.
5. **routing** — M15 auto-routing on the placed board (or the source board);
   the routed board is written to `routed_board.kicad_pcb`. Skipped when no
   `.kicad_pcb` is given.
6. **open** — optional: open the result in `pcbnew` (or `eeschema` for a
   schematic) as a detached process.

The source schematic and PCB files are never modified.

## CLI

```bash
phase1 erc project.kicad_sch --output build          # ERC only
phase1 bom project.kicad_sch --output build          # BOM only
phase1 flow project.kicad_sch --pcb project.kicad_pcb --autolayout --route --open
```

`phase1 erc` exits with code 2 when ERC reports errors, so it can gate CI.

## Limitations

- ERC and BOM depend on KiCad's own parser and project/library resolution.
- ERC findings are reported as-is; the engine does not auto-fix them.
- Auto-layout and auto-routing are candidates validated with KiCad DRC, not
  certified designs.
