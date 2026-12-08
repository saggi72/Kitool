# M09 — Circuit Understanding & Engineering Knowledge Base

## Architecture

```
M01–M08 pipeline
  -> knowledge stage        component knowledge, functions, relationships, evidence
  -> knowledge_rules stage  engineering rule evaluation
  -> topology_understanding 39 topology matchers + operating principles
  -> knowledge_graph        two-layer graph (electrical + engineering)
  -> ai_reasoning           controlled local AI explanation
  -> understanding output   twelve files in <analysis>/understanding/
```

## Engineering Knowledge Model

### Component knowledge

Each component carries reference, value, manufacturer, part number, category,
functional description, datasheet reference, pin functions, electrical
characteristics, absolute maximum ratings, recommended operating conditions,
thermal characteristics, operating modes, protection features and evidence IDs.

Provenance levels, strongest first:

| Level | Meaning |
|---|---|
| `DATASHEET_VERIFIED` | Value comes from a datasheet database entry |
| `LIBRARY_DERIVED` | Value comes from the KiCad library part |
| `USER_DEFINED` | Value comes from a user component database |
| `RULE_INFERRED` | Value inferred by an engineering rule |
| `AI_SUGGESTED` | Value suggested by local AI |
| `UNKNOWN` | No source available |

Nothing is filled in without a source. Missing data stays `UNKNOWN`.

### Circuit functions

Functions are grouped from M03 insights: power supply, DC-DC converter,
linear regulator, MCU control, communication interfaces, analog conditioning,
sensor interface, MOSFET/relay/motor driver, protection, measurement and
feedback. Each function records inputs, outputs, power requirement, main and
supporting components, operating principle, required conditions, dependencies,
evidence, confidence and review status.

### Relationships

Twelve relationship kinds: `POWERED_BY`, `CONTROLLED_BY`,
`SIGNAL_CONDITIONED_BY`, `DRIVES`, `PROTECTS`, `MEASURES`, `FEEDBACK_TO`,
`COMMUNICATES_WITH`, `DEPENDS_ON`, `CONVERTS_VOLTAGE`, `CONVERTS_SIGNAL`,
`SHARES_REFERENCE_GROUND`. Each carries evidence IDs.

## Topology understanding

39 supported topologies across five domains:

| Domain | Topologies |
|---|---|
| POWER | Buck, Boost, Buck-Boost, LDO, Input Protection, Reverse Polarity, Overcurrent, Voltage Divider, Current Sensing |
| CONTROL | MCU Minimum System, Reset, Clock, Boot, GPIO, PWM, ADC, DAC |
| COMMUNICATION | CAN, LIN, UART, RS232, RS485, SPI, I2C, Automotive Ethernet PHY |
| DRIVER | Low-side MOSFET, High-side MOSFET, Half-Bridge, H-Bridge, Relay, Solenoid, LED |
| ANALOG | Op-Amp Buffer, Non-inverting, Inverting, Active Filter, RC Filter, Comparator, Sensor Conditioning |

A topology that only partially matches returns `PARTIAL_MATCH` with the missing
elements listed, never a confident confirmation.

## Operating principles

Each principle has ten sections: purpose, input, processing, output, power,
control, protection, feedback, dependencies and limitations. Limitations list
what the data cannot support, such as missing datasheet operating conditions.

## Datasheet integration

Component databases are YAML or JSON keyed by part number. Every parameter
keeps value, unit, source and page. Absolute maximum ratings are kept separate
from recommended operating conditions. Datasheet entries take priority over
user entries; conflicting values produce conflict records instead of silent
overwrites. PDF extraction is optional (`pypdf`) and never required.

## Engineering rule engine

Rules live in `src/phase1/config/knowledge_rules.yaml`. Each rule declares ID, version,
category, description, required inputs, severity, suggested correction and
applicability. A rule whose required inputs are missing returns `NOT_VERIFIED`,
never `PASS`.

Implemented rules: CAN termination, decoupling capacitor, MCU reset pull-up,
MCU supply, gate series resistor, feedback divider, voltage divider, current
sensing, capacitor voltage rating and op-amp supply.

## Knowledge graph

Two strictly separate layers:

- **Electrical graph**: `HAS_PIN` and `CONNECTED_TO` edges only, from the parser.
- **Knowledge graph**: functions, relationships, datasheet parameters,
  engineering rules and evidence, all with provenance.

Queries: component to functions, function to components, power net to powered
components, signal source to destinations, component to datasheet parameters,
rule findings.

## Knowledge base storage

SQLite with schema version and migrations. Tables: components, datasheet
parameters, engineering rules and analysis history. Supports upsert, unique
keys, JSON import/export and reuse across projects. Project-specific analysis
results are stored separately from reusable knowledge.

## AI circuit reasoning

The AI receives the unified model, functional blocks, knowledge graph,
component knowledge, datasheet excerpts, rule results and evidence records.
Responses must be schema-valid JSON that classifies every claim as `FACT`,
`INFERENCE` or `HYPOTHESIS`, cites evidence IDs and marks unsupported claims.
Unknown components, nets or evidence IDs cause the whole response to be
`REJECTED`. AI never changes connectivity, pin status or rule conclusions.

## Output

```
analysis_output/<project>/<analysis_id>/understanding/
├── circuit_understanding.json
├── component_knowledge.json
├── topology_analysis.json
├── operating_principles.json
├── power_flow.json
├── signal_flow.json
├── knowledge_graph.json
├── engineering_review.json
├── datasheet_references.json
├── evidence_records.json
├── knowledge_conflicts.json
└── circuit_understanding_report.html
```

`power_flow.json` and `signal_flow.json` record `INSUFFICIENT_DATA` with a
reason when the data does not support them.

## CLI

```bash
phase1 understand ./project --output ./analysis_output
phase1 understand ./project --component-db datasheet.yaml --user-db user.yaml
phase1 understand ./project --knowledge-rules rules.yaml
phase1 understand ./project --no-ai
```

## Limitations

- Structural and rule-based analysis only: not ERC/DRC, simulation, safety or
  EMC certification.
- Datasheet values are only reported when a source provides them.
- Topology matching is heuristic; `PARTIAL_MATCH` means the data is incomplete.
- AI reasoning is a semantic aid, never a verified engineering result.
