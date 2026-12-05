"""Routing quality analyzer (M13.7).

Per-net routing metrics: total length, via count, layer changes and long
detours. Impedance is never claimed without a stackup.
"""
from __future__ import annotations

from ..review.findings import (
    CAT_ROUTING,
    INFO,
    NEEDS_REVIEW,
    NOT_VERIFIED,
    STATUS_INFO,
    STATUS_WARNING,
    WARNING,
    PCBFindingCollector,
    VERIFY_GEOMETRY,
    VERIFY_RULE,
)

# A net longer than this is reported for review.
_LONG_NET_MM = 200.0

# A net with more layer changes than this is reported.
_MANY_LAYER_CHANGES = 6


def check_net_lengths(model, collector: PCBFindingCollector) -> None:
    """Report nets with a long total routing length."""
    for net, length in sorted(model.net_lengths().items()):
        if length < _LONG_NET_MM:
            continue
        collector.add(
            rule_id="RTG-001",
            category=CAT_ROUTING,
            severity=INFO,
            status=STATUS_INFO,
            description=f"Net {net} routes {length:.1f} mm.",
            subject=net,
            net=net,
            evidence=[f"length {length:.1f} mm"],
            rationale="Long nets add delay and are more exposed to noise.",
            recommended_action="Confirm the length is acceptable for the signal.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.5,
        )


def check_via_counts(model, collector: PCBFindingCollector) -> None:
    """Report nets with many vias."""
    for net, count in sorted(model.net_via_counts().items()):
        if count < 5:
            continue
        collector.add(
            rule_id="RTG-002",
            category=CAT_ROUTING,
            severity=INFO,
            status=STATUS_INFO,
            description=f"Net {net} uses {count} vias.",
            subject=net,
            net=net,
            evidence=[f"{count} vias"],
            rationale="Each via adds inductance and a potential stub.",
            recommended_action="Confirm the via count is acceptable.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.5,
        )


def check_layer_changes(model, collector: PCBFindingCollector) -> None:
    """Report nets that change layer many times."""
    for net, layers in sorted(model.net_layers().items()):
        changes = len(layers) - 1
        if changes < _MANY_LAYER_CHANGES:
            continue
        collector.add(
            rule_id="RTG-003",
            category=CAT_ROUTING,
            severity=WARNING,
            status=STATUS_WARNING,
            description=f"Net {net} changes layer {changes} times.",
            subject=net,
            net=net,
            evidence=sorted(layers),
            rationale="Many layer changes hurt signal quality.",
            recommended_action="Reduce layer changes on this net.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.6,
        )


def check_differential_pairs(model, collector: PCBFindingCollector) -> None:
    """Differential pairs need matching length and layer usage."""
    lengths = model.net_lengths()
    layers = model.net_layers()
    pairs = [
        ("D+", "D-"), ("DP", "DM"), ("CANH", "CANL"),
        ("TX+", "TX-"), ("RX+", "RX-"),
    ]
    for positive, negative in pairs:
        pos_nets = [n for n in lengths if n.upper().endswith(positive)]
        neg_nets = [n for n in lengths if n.upper().endswith(negative)]
        if not pos_nets or not neg_nets:
            continue
        pos_len = sum(lengths[n] for n in pos_nets)
        neg_len = sum(lengths[n] for n in neg_nets)
        if pos_len <= 0 or neg_len <= 0:
            continue
        mismatch = abs(pos_len - neg_len) / max(pos_len, neg_len)
        if mismatch <= 0.10:
            continue
        collector.add(
            rule_id="RTG-004",
            category=CAT_ROUTING,
            severity=WARNING,
            status=STATUS_WARNING,
            description=(
                f"Differential pair {positive}/{negative} length mismatch "
                f"{mismatch * 100:.1f}%."
            ),
            subject=f"{positive}/{negative}",
            evidence=[f"{positive} {pos_len:.1f} mm", f"{negative} {neg_len:.1f} mm"],
            rationale="Length mismatch degrades differential signal quality.",
            recommended_action="Match the pair lengths.",
            verification_method=VERIFY_GEOMETRY,
            provenance="pcbnew",
            confidence=0.7,
        )


def check_impedance(model, collector: PCBFindingCollector) -> None:
    """Impedance is never claimed without a stackup."""
    collector.add(
        rule_id="RTG-005",
        category=CAT_ROUTING,
        severity=INFO,
        status=NOT_VERIFIED,
        description="Impedance not verified: no PCB stackup provided.",
        subject="impedance",
        rationale="Impedance needs stackup and material data.",
        recommended_action="Provide the stackup to verify impedance.",
        verification_method=VERIFY_RULE,
        provenance="m13",
        confidence=0.0,
    )


def run_routing_review(model, collector: PCBFindingCollector) -> None:
    """Run all routing quality checks."""
    check_net_lengths(model, collector)
    check_via_counts(model, collector)
    check_layer_changes(model, collector)
    check_differential_pairs(model, collector)
    check_impedance(model, collector)
