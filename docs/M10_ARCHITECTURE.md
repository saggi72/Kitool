# M10 — AI Circuit Design Review Assistant

## Architecture

```
M01–M09 pipeline
  -> design_review stage
       electrical  -> voltage, current, passive ratings
       power       -> input, DC-DC, LDO, power tree
       signal      -> MCU, communication, analog, signal paths
       protection  -> ten protection groups
       thermal     -> dissipation and junction temperature
       dfm         -> schematic manufacturability
       dft         -> schematic testability
  -> finding collector -> risk assessment -> recommendations
  -> optional AI review (validated)
  -> review output (fifteen files in <analysis>/review/)
```

Each review module is independent: new groups can be added without touching
the others.

## Finding model

Every finding carries finding ID, rule ID, category, title, description,
severity, risk level, related components/pins/nets, evidence IDs, datasheet
references, calculation details, assumptions, confidence, review status and
suggested action.

| Severity | Meaning |
|---|---|
| `CRITICAL` | Safety or function-breaking risk |
| `HIGH` | Likely malfunction or damage |
| `MEDIUM` | Degraded reliability or margin |
| `LOW` | Minor improvement |
| `INFO` | Observation or unverified item |

| Review status | Meaning |
|---|---|
| `OPEN` | Not yet reviewed |
| `CONFIRMED` | Reviewer agrees |
| `REJECTED` | Reviewer disagrees |
| `WAIVED` | Accepted risk with a reason |
| `FIXED` | Reviewer declares it fixed |
| `NEEDS_REVIEW` | Data missing, human decision required |

Findings are never merged across causes.

## Risk assessment

Risk level is derived from transparent rules: base risk from severity, one
level escalation when no evidence is cited, and a note when datasheet evidence
exists. AI confidence never decides the risk level.

## Review modules

### Electrical (M10.2)

- Logic-level compatibility between driver and receiver pins.
- ADC input range against the reference voltage.
- Capacitor voltage rating against the net voltage (1.2x margin).
- Resistor power, inductor current, diode reverse voltage ratings.

Without datasheet data every rating check returns `NEEDS_REVIEW`.

### Power (M10.3)

- Input fuse and TVS presence.
- DC-DC inductor, feedback divider and output capacitor.
- LDO dropout and output capacitor.
- Power tree: domains without an identified source.

Load current is never assumed.

### Signal (M10.4)

- MCU reset pull-up, clock, decoupling.
- CAN termination (only a resistor between CANH and CANL counts).
- I2C pull-ups, SPI chip select.
- Op-amp supply and ground.
- Signal nets with inputs but no driver.

### Protection (M10.5)

Reverse polarity, overvoltage, overcurrent, ESD, inductive load flyback,
thermal protection, short circuit, surge, undervoltage and output protection.
A protection device is never treated as proof of safety.

### Thermal (M10.6)

| Formula | Use |
|---|---|
| `P = I^2 * R` | Resistor power |
| `P = V * I` | Voltage-based power |
| `P = I^2 * RDS(on)` | MOSFET conduction loss |
| `P = (VIN - VOUT) * IOUT` | Linear regulator dissipation |
| `TJ = TA + P * RthJA` | Junction temperature estimate |

Every calculation records inputs and assumptions. Without the required inputs
the result is `NOT_VERIFIED`. Measured values are never claimed.

### DFM (M10.7.A)

Connector footprints and roles, component footprints, library definitions,
passive value parseability and BOM descriptions. PCB geometry is out of scope.

### DFT (M10.7.B)

Debug interface, reset accessibility, programming interface, power rail
measurement access and communication bus access. A missing test point is
`INFO` unless a test requirement is declared.

## Recommendations

Each finding with a suggested action produces a recommendation with proposed
action, technical reason, expected benefit, side effects, required
verification, datasheet evidence and a human-approval flag.

| Class | When |
|---|---|
| `REQUIRED_REVIEW` | CRITICAL or HIGH finding |
| `RECOMMENDED` | MEDIUM finding |
| `OPTIONAL` | LOW finding |
| `INFORMATIONAL` | INFO finding |

Recommendations never change component values or connections.

## AI design review

The AI receives findings, risk assessment, component knowledge, datasheet
evidence and calculations. It explains findings, assesses impact and suggests
additional checks. It may not create components, nets or datasheet values,
mark findings FIXED or WAIVED, skip rule findings or modify the schematic.
Output passes schema, reference, evidence and rule-conflict validation.
Without AI the rule-based review still runs.

## Human review workflow

Reviewers can confirm, reject, comment, waive, mark fixed or request
re-analysis. Every decision is appended to a history that is never
overwritten. A waiver requires a reason. A user-declared `FIXED` is kept
distinct from a verified fix.

## Output

```
analysis_output/<project>/<analysis_id>/review/
├── design_review.json
├── findings.json
├── risk_assessment.json
├── recommendations.json
├── electrical_review.json
├── power_review.json
├── signal_review.json
├── protection_review.json
├── thermal_review.json
├── dfm_review.json
├── dft_review.json
├── ai_review.json
├── review_decisions.json
├── review_manifest.json
└── design_review_report.html
```

The HTML report has fifteen sections and lists findings by severity, category
and review status.

## CLI

```bash
phase1 review ./project --output ./analysis_output
phase1 review ./project --component-db datasheet.yaml
phase1 review ./project --no-ai
```

## Limitations

- Structural and rule-based review only: not ERC/DRC, simulation, safety or
  EMC certification.
- Checks without datasheet data return `NOT_VERIFIED`.
- Thermal results are estimates with recorded assumptions, never measurements.
- AI review is a semantic aid, never a verified engineering result.
- M10 never modifies the schematic or netlist.
