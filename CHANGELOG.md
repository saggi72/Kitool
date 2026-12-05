# Changelog

All notable changes to the Phase 1 Circuit Intelligence Engine are documented here.
Format follows Keep a Changelog; versions use semantic versioning.

## [Unreleased]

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
- Validation severities are now loaded from `config/validation_rules.yaml`
  instead of being hardcoded.
- Findings carry a `status` field (`NOT_VERIFIED` by default).
- Test fixtures for DC/DC converter, STM32 + CAN, analog sensor, MOSFET driver,
  mixed-signal board and parser edge cases.

## [0.1.0] — baseline
- Initial engine: KiCad netlist export/parse, Pin Logic YAML, name-based block
  classification, bipartite connectivity graph, validation findings and
  JSON/YAML/HTML reports.
