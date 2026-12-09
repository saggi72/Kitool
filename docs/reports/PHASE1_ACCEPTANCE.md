# Phase 1 Acceptance Checklist

## M01 — KiCad parser
- [x] Export netlist through KiCad CLI, no hand-written approximation of electrical connectivity.
- [x] Parse references, values, footprints, library IDs, fields, properties, pins and nets.
- [x] Parse library pin definitions (`<libparts>`) and resolve pin status CONNECTED/UNCONNECTED/UNKNOWN with a recorded basis.
- [x] Fail clearly on missing CLI, invalid schematic or failed export.
- [x] Test at least one project from the target KiCad major version.
  Evidence (2026-12-09): `pic_programmer.kicad_sch` from the KiCad 10 demo
  set (`generator_version "10.0"`, file version 20260101) runs the full
  pipeline with kicad-cli 10.0.7: ERC 0 errors, BOM 56 rows, 63 components.
  Six further open-source schematics (KiCad 8 and 9 files) also run through
  the pipeline in `tests/test_m20_external_schematics.py`.

## M02 — Pin Logic
- [x] Validate schema version.
- [x] Match component references and pin numbers.
- [x] Report unknown component/pin entries.
- [x] Validate pin roles against a versioned role list.
- [x] Report block_hint conflicts with the rule engine.
- [x] Never modify actual net membership from Pin Logic.

## M03/M04 — Circuit model and graph
- [x] Every exported component and net is represented.
- [x] Every net node links to the corresponding component pin.
- [x] Stable IDs and versioned schemas.
- [x] Preserve evidence and source provenance.
- [x] Circuit insights and relationships carry evidence and review status.
- [x] Graph has component, pin, net and block nodes with HAS_PIN, CONNECTED_TO, BELONGS_TO, POWERED_BY, DEPENDS_ON and SIGNAL_TO edges.

## M05 — Functional blocks
- [x] Rules are external/configurable (`src/phase1/config/block_hierarchy.yaml`).
- [x] Every assignment includes evidence.
- [x] Ambiguous components remain NEEDS_REVIEW.
- [x] Multi-level hierarchy with primary and secondary roles.
- [x] Block records include input/output/internal nets and dependencies.
- [x] User override mechanism (M22.1).
  Evidence (2026-12-09): `phase1 override` assigns, reassigns, excludes,
  locks, unlocks and resets a component's block. Overrides are stored in a
  project-level YAML file (`block_overrides.yaml`) with a schema version,
  applied after the automatic classification, and a user lock is never
  replaced by the rule engine. 31 tests in
  `tests/test_m22_user_override.py`; end-to-end run on the power module
  moves U1 from DC_DC_CONVERTER to PROTECTION.

## M06 — Local AI
- [x] Providers for Ollama, LM Studio, OpenAI-compatible endpoints and pre-computed files.
- [x] Normalized payload; raw KiCad files are never sent.
- [x] Structured JSON output with schema validation.
- [x] AI suggestions validated against the netlist; unknown references rejected.
- [x] AI failures contained; rule engine always runs.
- [x] AI never changes netlist data or rule-engine conclusions.

## M07 — Validation and reports
- [x] Findings have rule ID, severity, subject, evidence and status.
- [x] Conflict resolution follows the documented data priority.
- [x] Machine-readable JSON/YAML and human-readable HTML are generated.
- [x] Manifest records engine/module versions, KiCad version, AI provider/model, input and configuration hashes, timestamp and analysis status.
- [x] Tests pass.
- [x] No unsupported claim of ERC, DRC, simulation, electrical safety or EMC compliance.

## M08 — System integration
- [x] Single entry point with staged pipeline and per-stage status/timing/error.
- [x] Stage isolation: optional stage failure does not abort the pipeline.
- [x] Unified circuit model with project, component, connectivity, block and validation sections.
- [x] Cross-module consistency checks (CONS-001..CONS-006).
- [x] Conflict records for human review; no automatic overwrite.
- [x] Waiver mechanism; waived findings keep evidence.
- [x] Structured output directory with 12 files.
- [x] Six CLI commands: analyze, validate, export, inspect, config, doctor.
- [x] Offline mode: AI disabled, rule engine fully functional.
- [x] AI cannot override connectivity or pin status.
- [x] Reproducible deterministic outputs.
- [x] Manifest with provenance, versions and hashes.
- [x] Documentation: `docs/M08_ARCHITECTURE.md`.

## M09 — Circuit understanding and knowledge base
- [x] Engineering Knowledge Model with six provenance levels.
- [x] 39 topology matchers with CONFIRMED/PARTIAL_MATCH status.
- [x] Operating principles with ten sections and evidence.
- [x] Datasheet integration with parameters, pages and conflict records.
- [x] Engineering rule engine returning NOT_VERIFIED when inputs are missing.
- [x] Two-layer knowledge graph (electrical vs engineering).
- [x] SQLite knowledge base with schema version, migrations and import/export.
- [x] Controlled AI reasoning with FACT/INFERENCE/HYPOTHESIS and evidence IDs.
- [x] Twelve M09 output files plus HTML report.
- [x] `understand` CLI command.
- [x] End-to-end tests on five boards plus failure scenarios.
- [x] Documentation: `docs/M09_ARCHITECTURE.md`.

## M10 — Design review assistant
- [x] Electrical Design Review with NOT_VERIFIED when data is missing.
- [x] Power Design Review including power tree.
- [x] Signal & Interface Review.
- [x] Protection Review with ten groups.
- [x] Thermal Review with recorded assumptions.
- [x] DFM and DFT schematic review.
- [x] Finding & Risk Engine with transparent risk levels.
- [x] Engineering Recommendation Engine with human approval.
- [x] Local AI Review with evidence validation.
- [x] Human Review Workflow with append-only history.
- [x] Fifteen output files plus HTML report.
- [x] `review` CLI command.
- [x] End-to-end tests on five boards plus failure scenarios.
- [x] Documentation: `docs/M10_ARCHITECTURE.md`.
- [x] No automatic schematic modification.

## M11 — GUI workspace
- [x] Desktop application starts and shuts down cleanly.
- [x] Main window with menu bar, toolbar, docks and status bar.
- [x] Project Explorer with search and context menu.
- [x] Schematic Viewer (SVG, zoom/pan; highlighting limitation documented).
- [x] Component Explorer.
- [x] Functional Block Explorer.
- [x] Power Tree and Signal Flow viewers.
- [x] Engineering Review Dashboard with filters and review actions.
- [x] AI Assistant panel.
- [x] Datasheet Browser with provenance.
- [x] Background worker model with cancellation.
- [x] Validated settings; API key never persisted.
- [x] Structured logging with secret stripping.
- [x] Headless GUI tests with pytest-qt.
- [x] Documentation: `docs/M11_ARCHITECTURE.md`.
- [x] Backend M01–M10 unchanged.

## M12 — PCB layout preparation
- [x] Reads real PCB projects through pcbnew (subprocess) and S-expression fallback.
- [x] Extracts footprint geometry, pads and board outline.
- [x] Maps schematic components to PCB footprints by reference and UUID.
- [x] Functional placement zones with evidence.
- [x] Component grouping (electrical, functional, critical placement).
- [x] Board geometry and connector placement.
- [x] Hard and soft placement constraints.
- [x] Routing requirements and net classification.
- [x] Placement priorities with evidence.
- [x] Preparation validator that blocks handoff on hard conflicts.
- [x] Unified layout specification with twelve output files.
- [x] GUI PCB tab.
- [x] End-to-end tests on a real KiCad PCB.
- [x] Documentation: `docs/M12_ARCHITECTURE.md`.
- [x] Backend M01–M11 unchanged.

## M13 — PCB design rule and layout review
- [x] PCB data analysis: tracks, vias, zones, net classes, design settings.
- [x] Connectivity and net integrity review.
- [x] Footprint and placement review with separate clearance types.
- [x] Functional zone compliance review.
- [x] Power and current path review with IPC-2221 estimate.
- [x] Thermal layout review without claiming junction temperature.
- [x] Routing quality review without claiming impedance.
- [x] DFM review using configured limits only.
- [x] Signal integrity risk review without claiming crosstalk.
- [x] KiCad DRC integration keeping original results.
- [x] Unified review engine with evidence and provenance.
- [x] Controlled AI review with schema and reference validation.
- [x] Fifteen output files plus HTML report.
- [x] PCB Review tab in the GUI.
- [x] `pcb-review` CLI command.
- [x] Tests pass; regression M01–M12 clean.
- [x] Documentation: `docs/M13_ARCHITECTURE.md`.
- [x] PCB file is never modified.

## M14 — PCB intelligent auto-layout
- [x] Unified placement data model with coordinate adapter.
- [x] Component role classification (18 roles) with evidence.
- [x] Topology recognition for power, control, communication and driver.
- [x] Functional groups with mobility (RIGID, SEMI_RIGID, FLEXIBLE).
- [x] Functional zone allocation.
- [x] Connector placement on board edges with mating clearance.
- [x] Rectangle collision geometry with rotation.
- [x] Hard and soft constraint engine; hard violations make a candidate INVALID.
- [x] Initial placement (connectors, groups, members, locked/fixed).
- [x] Simulated annealing optimization, deterministic for a given seed.
- [x] Routing-aware estimation (Manhattan, congestion).
- [x] Power path and thermal estimation without claiming junction temperature.
- [x] M13 feedback on the exported candidate.
- [x] Candidate comparison and ranking.
- [x] KiCad PCB export through pcbnew; source PCB never modified.
- [x] Thirteen output files plus HTML report.
- [x] Auto-Layout tab in the GUI.
- [x] `autolayout` CLI command.
- [x] Tests pass; regression M01–M13 clean.
- [x] Documentation: `docs/M14_ARCHITECTURE.md`.

## Release gate
Phase 1 is accepted only after tests pass against representative projects:
1. DC/DC power board.
2. MCU + CAN communication board.
3. Sensor/analog board.
4. MOSFET/actuator driver board.
5. Mixed-signal board.

Fixtures for all five boards are in `tests/fixtures/` and covered by the
end-to-end test suite. Running against real KiCad projects additionally
requires a KiCad installation with `kicad-cli`.

A successful parser run alone is not Phase 1 acceptance.
