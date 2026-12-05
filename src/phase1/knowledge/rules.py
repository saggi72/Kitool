"""Engineering Knowledge Rule Engine (M09.5).

Rules are loaded from config/knowledge_rules.yaml. Each rule declares its
category, required inputs, severity and suggested correction. A rule whose
required inputs are missing returns NOT_VERIFIED, never PASS.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

PASS = "PASS"
FAIL = "FAIL"
WARNING = "WARNING"
NOT_VERIFIED = "NOT_VERIFIED"
NEEDS_REVIEW = "NEEDS_REVIEW"


class KnowledgeRuleError(ValueError):
    pass


@dataclass
class KnowledgeRule:
    rule_id: str
    version: int
    category: str
    description: str
    required_inputs: list[str] = field(default_factory=list)
    severity: str = "WARNING"
    suggested_correction: str = ""
    applicability: str = ""


@dataclass
class RuleEvaluation:
    rule_id: str
    rule_version: int
    category: str
    status: str
    severity: str
    subject: str
    message: str
    evidence_ids: list[str] = field(default_factory=list)
    suggested_correction: str = ""

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "rule_version": self.rule_version,
            "category": self.category,
            "status": self.status,
            "severity": self.severity,
            "subject": self.subject,
            "message": self.message,
            "evidence_ids": list(self.evidence_ids),
            "suggested_correction": self.suggested_correction,
        }


def load_knowledge_rules(path: Path | None) -> list[KnowledgeRule]:
    if path is None or not Path(path).is_file():
        return []
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if data.get("schema_version") != 1:
        raise KnowledgeRuleError("Knowledge rules must declare schema_version: 1.")
    rules: list[KnowledgeRule] = []
    for entry in data.get("rules", []):
        rule_id = str(entry.get("id", "")).strip()
        if not rule_id:
            raise KnowledgeRuleError("Knowledge rule without id.")
        rules.append(KnowledgeRule(
            rule_id=rule_id,
            version=int(entry.get("version", 1)),
            category=str(entry.get("category", "")),
            description=str(entry.get("description", "")),
            required_inputs=[str(i) for i in entry.get("required_inputs", [])],
            severity=str(entry.get("severity", "WARNING")).upper(),
            suggested_correction=str(entry.get("suggested_correction", "")),
            applicability=str(entry.get("applicability", "")),
        ))
    return rules


def _eval(
    rule: KnowledgeRule,
    status: str,
    subject: str,
    message: str,
    evidence_ids: list[str] | None = None,
) -> RuleEvaluation:
    return RuleEvaluation(
        rule_id=rule.rule_id,
        rule_version=rule.version,
        category=rule.category,
        status=status,
        severity=rule.severity,
        subject=subject,
        message=message,
        evidence_ids=evidence_ids or [],
        suggested_correction=rule.suggested_correction,
    )


def _not_verified(rule: KnowledgeRule, subject: str, missing: list[str]) -> RuleEvaluation:
    return _eval(
        rule, NOT_VERIFIED, subject,
        f"Required input(s) missing: {', '.join(missing)}.",
    )


def evaluate_rules(
    rules: list[KnowledgeRule],
    ctx,
    component_knowledge,
    evidence_store,
) -> list[RuleEvaluation]:
    """Evaluate all knowledge rules against the circuit context."""
    evaluations: list[RuleEvaluation] = []
    knowledge_by_ref = {k.reference: k for k in component_knowledge}
    power_nets = ctx.power_nets()
    ground_nets = ctx.ground_nets()

    for rule in rules:
        handler = _HANDLERS.get(rule.rule_id)
        if handler is None:
            evaluations.append(_eval(
                rule, NOT_VERIFIED, "circuit",
                "No evaluation logic implemented for this rule.",
            ))
            continue
        evaluations.extend(handler(rule, ctx, knowledge_by_ref, evidence_store,
                                   power_nets, ground_nets))
    return evaluations


# --- rule handlers --------------------------------------------------------

def _rule_can_termination(rule, ctx, knowledge, store, power_nets, ground_nets):
    """CAN bus needs a 120 ohm termination resistor between CANH and CANL."""
    results = []
    for comp in ctx.components:
        names = ctx.pin_names(comp.reference)
        if not ({"CANH", "CANL"} <= names):
            continue
        canh_nets = ctx.nets_with_pin_name(comp.reference, "CANH")
        canl_nets = ctx.nets_with_pin_name(comp.reference, "CANL")
        if not canh_nets or not canl_nets:
            results.append(_not_verified(rule, comp.reference, ["CANH/CANL nets"]))
            continue
        termination = []
        for ref in ctx.refs_on(next(iter(canh_nets))):
            if ref == comp.reference:
                continue
            other_nets = ctx.ref_nets.get(ref, set())
            if other_nets & canl_nets:
                termination.append(ref)
        if termination:
            evidence_id = store.add(
                kind="RULE", source_module="knowledge.rules",
                source_object_id=f"{rule.rule_id}:{comp.reference}",
                description=f"Termination resistor(s) between CANH and CANL: {', '.join(termination)}",
                provenance="RULE_INFERRED", confidence=0.8,
            )
            results.append(_eval(
                rule, PASS, comp.reference,
                f"CAN termination present: {', '.join(termination)}.",
                [evidence_id],
            ))
        else:
            results.append(_eval(
                rule, WARNING, comp.reference,
                "No termination resistor detected between CANH and CANL.",
            ))
    return results


def _rule_decoupling(rule, ctx, knowledge, store, power_nets, ground_nets):
    """Every IC with a power_in pin should have a nearby decoupling capacitor."""
    results = []
    for comp in ctx.components:
        power_pins = [
            p for p in comp.pins
            if p.electrical_type.strip().lower() == "power_in"
        ]
        if not power_pins or len(comp.pins) < 3:
            continue
        comp_power_nets = {
            ctx.pin_net.get((comp.reference, p.number)) for p in power_pins
        } - {None}
        comp_power_nets &= power_nets
        if not comp_power_nets:
            continue
        has_decoupling = False
        for other in ctx.components:
            if other.reference == comp.reference:
                continue
            other_nets = ctx.ref_nets.get(other.reference, set())
            if other_nets & comp_power_nets and other_nets & ground_nets \
                    and len(other.pins) == 2:
                has_decoupling = True
                break
        if has_decoupling:
            results.append(_eval(
                rule, PASS, comp.reference,
                "Decoupling capacitor present on the supply net.",
            ))
        else:
            results.append(_eval(
                rule, WARNING, comp.reference,
                "No decoupling capacitor detected on the supply net.",
            ))
    return results


def _rule_reset_pullup(rule, ctx, knowledge, store, power_nets, ground_nets):
    """MCU reset pin should have a pull-up resistor to a power net."""
    from ..circuit.helpers import RESET_PIN_NAMES, is_mcu, is_resistor

    results = []
    for comp in ctx.components:
        if not is_mcu(ctx, comp.reference):
            continue
        reset_nets = ctx.nets_with_pin_name(comp.reference, *RESET_PIN_NAMES)
        if not reset_nets:
            continue
        for net in reset_nets:
            pullup = None
            for ref in ctx.refs_on(net):
                if ref == comp.reference or not is_resistor(ctx, ref):
                    continue
                other = None
                for p in ctx.by_ref[ref].pins:
                    candidate = ctx.pin_net.get((ref, p.number))
                    if candidate and candidate != net:
                        other = candidate
                if other and other in power_nets:
                    pullup = ref
                    break
            if pullup:
                results.append(_eval(
                    rule, PASS, comp.reference,
                    f"Reset net {net} has pull-up {pullup}.",
                ))
            else:
                results.append(_eval(
                    rule, WARNING, comp.reference,
                    f"Reset net {net} has no pull-up resistor to a power net.",
                ))
    return results


def _rule_gate_resistor(rule, ctx, knowledge, store, power_nets, ground_nets):
    """FET gate should be driven through a series resistor."""
    from ..circuit.helpers import is_fet, is_resistor

    results = []
    for comp in ctx.components:
        if not is_fet(ctx, comp.reference):
            continue
        gate_nets = ctx.nets_with_pin_name(comp.reference, "G", "GATE")
        if not gate_nets:
            results.append(_not_verified(rule, comp.reference, ["gate net"]))
            continue
        series = [
            ref for net in gate_nets for ref in ctx.refs_on(net)
            if ref != comp.reference and is_resistor(ctx, ref)
        ]
        if series:
            results.append(_eval(
                rule, PASS, comp.reference,
                f"Gate series resistor(s): {', '.join(sorted(set(series)))}.",
            ))
        else:
            results.append(_eval(
                rule, WARNING, comp.reference,
                "No series gate resistor detected.",
            ))
    return results


def _rule_feedback_divider(rule, ctx, knowledge, store, power_nets, ground_nets):
    """Regulator feedback pin should connect to a resistor divider."""
    from ..circuit.helpers import FB_PIN_NAMES, is_regulator, is_resistor

    results = []
    for comp in ctx.components:
        if not is_regulator(ctx, comp.reference):
            continue
        fb_nets = ctx.nets_with_pin_name(comp.reference, *FB_PIN_NAMES)
        if not fb_nets:
            continue
        for net in fb_nets:
            resistors = [
                ref for ref in ctx.refs_on(net)
                if ref != comp.reference and is_resistor(ctx, ref)
            ]
            if len(resistors) >= 2:
                results.append(_eval(
                    rule, PASS, comp.reference,
                    f"Feedback divider on {net}: {', '.join(sorted(resistors))}.",
                ))
            elif resistors:
                results.append(_eval(
                    rule, NEEDS_REVIEW, comp.reference,
                    f"Only one resistor on feedback net {net}; divider may be incomplete.",
                ))
            else:
                results.append(_eval(
                    rule, WARNING, comp.reference,
                    f"No feedback resistor on {net}.",
                ))
    return results


def _rule_voltage_divider(rule, ctx, knowledge, store, power_nets, ground_nets):
    """Voltage divider: two resistors in series between power and ground."""
    from ..circuit.helpers import is_resistor, is_voltage_divider

    results = []
    resistors = [c.reference for c in ctx.components if is_resistor(ctx, c.reference)]
    seen: set[tuple[str, str]] = set()
    for i, ref_a in enumerate(resistors):
        for ref_b in resistors[i + 1:]:
            if (ref_a, ref_b) in seen:
                continue
            seen.add((ref_a, ref_b))
            if is_voltage_divider(ctx, ref_a, ref_b):
                shared = ctx.shared_nets(ref_a, ref_b)
                results.append(_eval(
                    rule, PASS, f"{ref_a}/{ref_b}",
                    f"Voltage divider between power and ground via {', '.join(sorted(shared))}.",
                ))
    return results


def _rule_current_sense(rule, ctx, knowledge, store, power_nets, ground_nets):
    """Current sensing needs a shunt resistor on a power path."""
    from ..circuit.helpers import is_current_sense

    results = []
    for comp in ctx.components:
        if is_current_sense(ctx, comp.reference):
            results.append(_eval(
                rule, PASS, comp.reference,
                "Current-sense shunt resistor detected.",
            ))
    return results


def _rule_opamp_supply(rule, ctx, knowledge, store, power_nets, ground_nets):
    """Op-amp supply pins should connect to power and ground nets."""
    from ..circuit.helpers import is_opamp

    results = []
    for comp in ctx.components:
        if not is_opamp(ctx, comp.reference):
            continue
        nets = ctx.ref_nets.get(comp.reference, set())
        has_power = bool(nets & power_nets)
        has_ground = bool(nets & ground_nets)
        if has_power and has_ground:
            results.append(_eval(
                rule, PASS, comp.reference,
                "Op-amp supply connected to power and ground.",
            ))
        else:
            missing = []
            if not has_power:
                missing.append("power net")
            if not has_ground:
                missing.append("ground net")
            results.append(_eval(
                rule, WARNING, comp.reference,
                f"Op-amp supply missing: {', '.join(missing)}.",
            ))
    return results


def _rule_mcu_supply(rule, ctx, knowledge, store, power_nets, ground_nets):
    """MCU supply pins should connect to a power net and ground."""
    from ..circuit.helpers import is_mcu

    results = []
    for comp in ctx.components:
        if not is_mcu(ctx, comp.reference):
            continue
        nets = ctx.ref_nets.get(comp.reference, set())
        if nets & power_nets and nets & ground_nets:
            results.append(_eval(
                rule, PASS, comp.reference,
                "MCU supply connected to power and ground.",
            ))
        else:
            results.append(_eval(
                rule, WARNING, comp.reference,
                "MCU supply connection incomplete.",
            ))
    return results


def _rule_cap_voltage_rating(rule, ctx, knowledge, store, power_nets, ground_nets):
    """Capacitor voltage rating must exceed the net voltage when known."""
    results = []
    for comp in ctx.components:
        k = knowledge.get(comp.reference)
        if k is None or not k.recommended_operating:
            continue
        rating = next(
            (p for p in k.recommended_operating if "voltage" in p.name.lower()),
            None,
        )
        if rating is None or rating.value is None:
            continue
        nets = ctx.ref_nets.get(comp.reference, set()) & power_nets
        if not nets:
            continue
        # Net voltage is only known when the net name encodes it (e.g. 12V).
        import re

        for net in nets:
            match = re.search(r"(\d+)V", net, re.IGNORECASE)
            if not match:
                results.append(_not_verified(
                    rule, comp.reference, [f"voltage of net {net}"],
                ))
                continue
            net_voltage = float(match.group(1))
            try:
                rating_value = float(rating.value)
            except (TypeError, ValueError):
                results.append(_not_verified(rule, comp.reference, ["numeric rating"]))
                continue
            if rating_value >= net_voltage * 1.2:
                results.append(_eval(
                    rule, PASS, comp.reference,
                    f"Rating {rating_value}{rating.unit} vs net {net} ({net_voltage}V).",
                ))
            else:
                results.append(_eval(
                    rule, FAIL, comp.reference,
                    f"Rating {rating_value}{rating.unit} below net {net} ({net_voltage}V).",
                ))
    return results


_HANDLERS = {
    "KN-CAN-001": _rule_can_termination,
    "KN-PWR-001": _rule_decoupling,
    "KN-MCU-001": _rule_reset_pullup,
    "KN-MCU-002": _rule_mcu_supply,
    "KN-DRV-001": _rule_gate_resistor,
    "KN-PWR-002": _rule_feedback_divider,
    "KN-PWR-003": _rule_voltage_divider,
    "KN-PWR-004": _rule_current_sense,
    "KN-PWR-005": _rule_cap_voltage_rating,
    "KN-ANA-001": _rule_opamp_supply,
}
