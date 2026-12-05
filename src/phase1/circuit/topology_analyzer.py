"""Circuit topology analysis orchestrator (M03).

Combines power, signal and relationship analyzers into one result with
per-component functional roles. Every conclusion carries evidence; when the
available data is not conclusive the status is NEEDS_REVIEW.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..models import CircuitInsight, CircuitRelationship, ComponentAnalysis, Component, Net
from .helpers import CircuitContext
from .power_analyzer import analyze_power
from .relationship_analyzer import analyze_relationships
from .signal_analyzer import analyze_signal

# Insight kind -> functional role name used in component analysis.
_ROLE_BY_KIND = {
    "POWER_INPUT": "POWER_INPUT",
    "FUSE": "PROTECTION_FUSE",
    "TVS_PROTECTION": "PROTECTION_TVS",
    "REVERSE_POLARITY": "PROTECTION_REVERSE_POLARITY",
    "DC_DC_BUCK": "POWER_CONVERSION",
    "DC_DC_BOOST": "POWER_CONVERSION",
    "LDO": "POWER_CONVERSION",
    "POWER_CONVERSION_UNKNOWN": "POWER_CONVERSION",
    "FEEDBACK_DIVIDER": "FEEDBACK_NETWORK",
    "POWER_OUTPUT": "POWER_OUTPUT",
    "POWER_CAPACITOR": "POWER_DISTRIBUTION",
    "GATE_NETWORK": "GATE_NETWORK",
    "MCU": "MCU",
    "CLOCK": "CLOCK",
    "RESET": "RESET",
    "BOOT": "BOOT",
    "DEBUG": "DEBUG",
    "DECOUPLING": "DECOUPLING",
    "CAN": "COMMUNICATION_CAN",
    "UART": "COMMUNICATION_UART",
    "USB": "COMMUNICATION_USB",
    "RS485": "COMMUNICATION_RS485",
    "ETHERNET": "COMMUNICATION_ETHERNET",
    "SENSOR": "SENSOR",
    "OPAMP": "SIGNAL_CONDITIONING",
    "ADC": "SIGNAL_CONDITIONING",
    "RC_FILTER": "SIGNAL_CONDITIONING",
    "MOSFET": "ACTUATOR_DRIVER",
    "BJT": "ACTUATOR_DRIVER",
    "GATE_DRIVER": "ACTUATOR_DRIVER",
    "FLYBACK_DIODE": "ACTUATOR_DRIVER",
    "CONNECTOR": "CONNECTOR",
}

# Roles that describe a component itself rather than a circuit it belongs to.
_SELF_ROLES = {
    "POWER_INPUT", "PROTECTION_FUSE", "PROTECTION_TVS",
    "PROTECTION_REVERSE_POLARITY", "POWER_CONVERSION", "POWER_OUTPUT",
    "MCU", "CLOCK", "RESET", "BOOT", "DEBUG", "DECOUPLING",
    "COMMUNICATION_CAN", "COMMUNICATION_UART", "COMMUNICATION_USB",
    "COMMUNICATION_RS485", "COMMUNICATION_ETHERNET", "SENSOR",
    "SIGNAL_CONDITIONING", "ACTUATOR_DRIVER", "CONNECTOR",
}


@dataclass
class TopologyResult:
    insights: list[CircuitInsight] = field(default_factory=list)
    relationships: list[CircuitRelationship] = field(default_factory=list)
    component_analysis: list[ComponentAnalysis] = field(default_factory=list)


def _build_component_analysis(
    components: list[Component], insights: list[CircuitInsight]
) -> list[ComponentAnalysis]:
    by_ref: dict[str, ComponentAnalysis] = {}
    needs_review: dict[str, bool] = {}
    for comp in components:
        by_ref[comp.reference] = ComponentAnalysis(reference=comp.reference)
        needs_review[comp.reference] = False

    for insight in insights:
        role = _ROLE_BY_KIND.get(insight.kind)
        if role is None:
            continue
        for ref in insight.components:
            analysis = by_ref.get(ref)
            if analysis is None:
                continue
            if role not in analysis.roles:
                analysis.roles.append(role)
            analysis.evidence.extend(
                f"{insight.insight_id}: {item}" for item in insight.evidence
            )
            analysis.confidence = max(analysis.confidence, insight.confidence)
            if insight.status == "NEEDS_REVIEW":
                needs_review[ref] = True

    for analysis in by_ref.values():
        if not analysis.roles:
            analysis.status = "NEEDS_REVIEW"
            analysis.evidence.append("No circuit role detected from available data")
            continue
        self_roles = [r for r in analysis.roles if r in _SELF_ROLES]
        analysis.primary_role = self_roles[0] if self_roles else analysis.roles[0]
        analysis.status = "NEEDS_REVIEW" if needs_review[analysis.reference] else "SUGGESTED"
    return list(by_ref.values())


def analyze_topology(components: list[Component], nets: list[Net]) -> TopologyResult:
    ctx = CircuitContext(components=components, nets=nets)
    insights = analyze_power(ctx) + analyze_signal(ctx)
    relationships = analyze_relationships(ctx)
    component_analysis = _build_component_analysis(components, insights)
    return TopologyResult(
        insights=insights,
        relationships=relationships,
        component_analysis=component_analysis,
    )
