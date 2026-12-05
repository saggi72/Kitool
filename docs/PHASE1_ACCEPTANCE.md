# Phase 1 Acceptance Checklist

## M01 — KiCad parser
- [ ] Export netlist through KiCad CLI, no hand-written approximation of electrical connectivity.
- [ ] Parse references, values, footprints, library IDs, fields, pins and nets.
- [ ] Fail clearly on missing CLI, invalid schematic or failed export.
- [ ] Test at least one project from the target KiCad major version.

## M02 — Pin Logic
- [ ] Validate schema version.
- [ ] Match component references and pin numbers.
- [ ] Report unknown component/pin entries.
- [ ] Never modify actual net membership from Pin Logic.

## M03/M04 — Circuit model and graph
- [ ] Every exported component and net is represented.
- [ ] Every net node links to the corresponding component pin.
- [ ] Stable IDs and versioned schemas.
- [ ] Preserve evidence and source provenance.

## M05 — Functional blocks
- [ ] Rules are external/configurable.
- [ ] Every assignment includes evidence.
- [ ] Ambiguous components remain NEEDS_REVIEW.
- [ ] User override mechanism is planned before production integration.

## M06 — Validation and reports
- [ ] Findings have rule ID, severity, subject and evidence.
- [ ] Machine-readable JSON and human-readable HTML are generated.
- [ ] Tests pass.
- [ ] No unsupported claim of ERC, DRC, simulation, electrical safety or EMC compliance.

## Release gate
Phase 1 is accepted only after tests pass against representative projects:
1. DC/DC power board.
2. MCU + CAN communication board.
3. Sensor/analog board.
4. MOSFET/actuator driver board.
5. Mixed-signal board.

A successful parser run alone is not Phase 1 acceptance.
