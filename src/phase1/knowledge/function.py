"""Circuit Function Knowledge (M09.1.B).

Describes what a functional block does: inputs, outputs, power, main and
supporting components, operating principle, conditions, dependencies and
evidence. Built from M03 insights and M05 blocks.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Function catalogue: function_id -> display name and category.
FUNCTION_CATALOG: dict[str, dict] = {
    "POWER_SUPPLY": {"name": "Power Supply", "category": "POWER"},
    "DC_DC_CONVERTER": {"name": "DC-DC Converter", "category": "POWER"},
    "LINEAR_REGULATOR": {"name": "Linear Regulator", "category": "POWER"},
    "MCU_CONTROL": {"name": "MCU Control", "category": "CONTROL"},
    "COMMUNICATION_INTERFACE": {"name": "Communication Interface", "category": "COMMUNICATION"},
    "CAN": {"name": "CAN Interface", "category": "COMMUNICATION"},
    "LIN": {"name": "LIN Interface", "category": "COMMUNICATION"},
    "UART": {"name": "UART Interface", "category": "COMMUNICATION"},
    "SPI": {"name": "SPI Interface", "category": "COMMUNICATION"},
    "I2C": {"name": "I2C Interface", "category": "COMMUNICATION"},
    "ANALOG_CONDITIONING": {"name": "Analog Signal Conditioning", "category": "ANALOG"},
    "SENSOR_INTERFACE": {"name": "Sensor Interface", "category": "ANALOG"},
    "MOSFET_DRIVER": {"name": "MOSFET Driver", "category": "DRIVER"},
    "RELAY_DRIVER": {"name": "Relay Driver", "category": "DRIVER"},
    "MOTOR_DRIVER": {"name": "Motor Driver", "category": "DRIVER"},
    "PROTECTION": {"name": "Protection Circuit", "category": "PROTECTION"},
    "MEASUREMENT": {"name": "Measurement Circuit", "category": "ANALOG"},
    "FEEDBACK": {"name": "Feedback Circuit", "category": "CONTROL"},
}

# M03 insight kind -> function id.
_KIND_TO_FUNCTION = {
    "POWER_INPUT": "POWER_SUPPLY",
    "POWER_OUTPUT": "POWER_SUPPLY",
    "POWER_DISTRIBUTION": "POWER_SUPPLY",
    "POWER_CAPACITOR": "POWER_SUPPLY",
    "DC_DC_BUCK": "DC_DC_CONVERTER",
    "DC_DC_BOOST": "DC_DC_CONVERTER",
    "DC_DC_BUCK_BOOST": "DC_DC_CONVERTER",
    "LDO": "LINEAR_REGULATOR",
    "POWER_CONVERSION_UNKNOWN": "DC_DC_CONVERTER",
    "FEEDBACK_DIVIDER": "FEEDBACK",
    "FUSE": "PROTECTION",
    "TVS_PROTECTION": "PROTECTION",
    "REVERSE_POLARITY": "PROTECTION",
    "OVERCURRENT_PROTECTION": "PROTECTION",
    "MCU": "MCU_CONTROL",
    "CLOCK": "MCU_CONTROL",
    "RESET": "MCU_CONTROL",
    "BOOT": "MCU_CONTROL",
    "DEBUG": "MCU_CONTROL",
    "DECOUPLING": "POWER_SUPPLY",
    "CAN": "CAN",
    "LIN": "LIN",
    "UART": "UART",
    "SPI": "SPI",
    "I2C": "I2C",
    "USB": "COMMUNICATION_INTERFACE",
    "RS485": "COMMUNICATION_INTERFACE",
    "ETHERNET": "COMMUNICATION_INTERFACE",
    "SENSOR": "SENSOR_INTERFACE",
    "OPAMP": "ANALOG_CONDITIONING",
    "ADC": "ANALOG_CONDITIONING",
    "DAC": "ANALOG_CONDITIONING",
    "RC_FILTER": "ANALOG_CONDITIONING",
    "ACTIVE_FILTER": "ANALOG_CONDITIONING",
    "COMPARATOR": "ANALOG_CONDITIONING",
    "CURRENT_SENSE": "MEASUREMENT",
    "VOLTAGE_DIVIDER": "MEASUREMENT",
    "MOSFET": "MOSFET_DRIVER",
    "BJT": "MOSFET_DRIVER",
    "GATE_DRIVER": "MOSFET_DRIVER",
    "GATE_NETWORK": "MOSFET_DRIVER",
    "FLYBACK_DIODE": "MOSFET_DRIVER",
    "HALF_BRIDGE": "MOTOR_DRIVER",
    "H_BRIDGE": "MOTOR_DRIVER",
    "RELAY": "RELAY_DRIVER",
    "LED_DRIVER": "DRIVER",
}


@dataclass
class CircuitFunction:
    function_id: str
    function_name: str
    category: str
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    power_requirement: list[str] = field(default_factory=list)
    main_components: list[str] = field(default_factory=list)
    supporting_components: list[str] = field(default_factory=list)
    operating_principle: str = ""
    required_conditions: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0
    review_status: str = "NEEDS_REVIEW"

    def to_dict(self) -> dict:
        return {
            "function_id": self.function_id,
            "function_name": self.function_name,
            "category": self.category,
            "inputs": list(self.inputs),
            "outputs": list(self.outputs),
            "power_requirement": list(self.power_requirement),
            "main_components": list(self.main_components),
            "supporting_components": list(self.supporting_components),
            "operating_principle": self.operating_principle,
            "required_conditions": list(self.required_conditions),
            "dependencies": list(self.dependencies),
            "evidence_ids": list(self.evidence_ids),
            "confidence": round(self.confidence, 3),
            "review_status": self.review_status,
        }


def build_functions(topology, functional_blocks, evidence_store) -> list[CircuitFunction]:
    """Group M03 insights into circuit functions with evidence."""
    if topology is None:
        return []

    # Group insights by function id.
    grouped: dict[str, list] = {}
    for insight in topology.insights:
        function_id = _KIND_TO_FUNCTION.get(insight.kind)
        if function_id is None:
            continue
        grouped.setdefault(function_id, []).append(insight)

    # Block nets for input/output enrichment.
    block_nets: dict[str, dict] = {}
    for block in (functional_blocks or {}).get("blocks", []):
        for ref in block.get("components", []):
            block_nets.setdefault(ref, block)

    functions: list[CircuitFunction] = []
    for function_id, insights in sorted(grouped.items()):
        catalog = FUNCTION_CATALOG.get(function_id, {
            "name": function_id, "category": "OTHER",
        })
        components: list[str] = []
        nets: list[str] = []
        evidence_ids: list[str] = []
        confidence = 0.0
        needs_review = False
        for insight in insights:
            for ref in insight.components:
                if ref not in components:
                    components.append(ref)
            for net in insight.nets:
                if net not in nets:
                    nets.append(net)
            evidence_ids.append(evidence_store.add(
                kind="RULE",
                source_module="circuit",
                source_object_id=insight.insight_id,
                description=f"{insight.kind}: " + "; ".join(insight.evidence[:2]),
                provenance="RULE_INFERRED",
                confidence=insight.confidence,
                requires_review=insight.status == "NEEDS_REVIEW",
                data={"kind": insight.kind, "components": insight.components},
            ))
            confidence = max(confidence, insight.confidence)
            if insight.status == "NEEDS_REVIEW":
                needs_review = True

        # Main components: those carrying the function's own role.
        main = [r for r in components if r in block_nets] or components[:1]
        supporting = [r for r in components if r not in main]

        functions.append(CircuitFunction(
            function_id=function_id,
            function_name=catalog["name"],
            category=catalog["category"],
            inputs=sorted(nets),
            outputs=[],
            main_components=sorted(main),
            supporting_components=sorted(supporting),
            evidence_ids=evidence_ids,
            confidence=confidence,
            review_status="NEEDS_REVIEW" if needs_review else "SUGGESTED",
        ))
    return functions
