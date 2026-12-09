"""Automatic net class engine (M22.2).

Classifies every net from connectivity, pin functions and naming evidence,
then computes the track width from the design current with the IPC-2221B
model in ``pcb.track_sizing``. The width is never a hard-coded default: it
comes from the current, the copper weight and the allowed temperature rise.

The engine keeps four widths apart:

  calculated_min_mm  - the IPC-2221B minimum for the current
  design_width_mm    - the calculated minimum times the margin, rounded up
                       to the manufacturing grid
  manufacturing_min  - the fabrication minimum for the classification
  routed_width_mm    - what the board actually uses (filled by the review)

A net without a current stays UNKNOWN: the engine never guesses a current
from the net name.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .track_sizing import width_for_current

SCHEMA_VERSION = 1

# Classifications.
NC_POWER = "POWER"
NC_GROUND = "GROUND"
NC_HIGH_CURRENT = "HIGH_CURRENT"
NC_SIGNAL = "SIGNAL"
NC_ANALOG = "ANALOG"
NC_CLOCK = "CLOCK"
NC_DIFFERENTIAL = "DIFFERENTIAL"
NC_HIGH_SPEED = "HIGH_SPEED"
NC_PROTECTION = "PROTECTION"
NC_UNKNOWN = "UNKNOWN"

CLASSIFICATIONS = {
    NC_POWER, NC_GROUND, NC_HIGH_CURRENT, NC_SIGNAL, NC_ANALOG,
    NC_CLOCK, NC_DIFFERENTIAL, NC_HIGH_SPEED, NC_PROTECTION, NC_UNKNOWN,
}

# Statuses.
STATUS_SUGGESTED = "SUGGESTED"
STATUS_NEEDS_REVIEW = "NEEDS_REVIEW"
STATUS_NOT_VERIFIED = "NOT_VERIFIED"

# Design grid the design width is rounded up to, in mm.
DESIGN_GRID_MM = 0.05

# A current above this makes a net HIGH_CURRENT.
HIGH_CURRENT_A = 1.0


class NetClassError(ValueError):
    pass


@dataclass
class NetClassSpec:
    """One generated net class."""

    name: str
    classification: str
    nets: list[str] = field(default_factory=list)
    current_a: float | None = None
    copper_oz: str = "1oz"
    layer: str = "external"
    rise_c: float = 10.0
    calculated_min_mm: float | None = None
    design_width_mm: float | None = None
    manufacturing_min_mm: float | None = None
    routed_width_mm: float | None = None
    margin: float = 1.0
    clearance_mm: float = 0.2
    via_diameter_mm: float = 0.6
    via_drill_mm: float = 0.3
    evidence: list[str] = field(default_factory=list)
    status: str = STATUS_SUGGESTED

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "classification": self.classification,
            "nets": list(self.nets),
            "current_a": self.current_a,
            "copper_oz": self.copper_oz,
            "layer": self.layer,
            "rise_c": self.rise_c,
            "calculated_min_mm": (
                round(self.calculated_min_mm, 4)
                if self.calculated_min_mm is not None else None
            ),
            "design_width_mm": (
                round(self.design_width_mm, 4)
                if self.design_width_mm is not None else None
            ),
            "manufacturing_min_mm": self.manufacturing_min_mm,
            "routed_width_mm": self.routed_width_mm,
            "margin": self.margin,
            "clearance_mm": self.clearance_mm,
            "via_diameter_mm": self.via_diameter_mm,
            "via_drill_mm": self.via_drill_mm,
            "evidence": list(self.evidence),
            "status": self.status,
        }


@dataclass
class NetClassConfig:
    """Rules loaded from net_class_rules.yaml."""

    default_oz: str = "1oz"
    layer: str = "external"
    rise_c: float = 10.0
    margin: dict[str, float] = field(default_factory=dict)
    manufacturing_min_mm: dict[str, float] = field(default_factory=dict)
    clearance_mm: dict[str, float] = field(default_factory=dict)
    via: dict[str, dict] = field(default_factory=dict)
    class_names: dict[str, str] = field(default_factory=dict)
    name_hints: dict[str, list[str]] = field(default_factory=dict)


def load_net_class_config(path: Path | None) -> NetClassConfig:
    """Load the net class rules. A missing file gives the built-in defaults."""
    config = NetClassConfig(
        margin={c: 1.0 for c in CLASSIFICATIONS},
        manufacturing_min_mm={c: 0.15 for c in CLASSIFICATIONS},
        clearance_mm={c: 0.2 for c in CLASSIFICATIONS},
        via={c: {"diameter_mm": 0.6, "drill_mm": 0.3} for c in CLASSIFICATIONS},
        class_names={c: c.title() for c in CLASSIFICATIONS},
        name_hints={},
    )
    if path is None:
        return config
    path = Path(path)
    if not path.is_file():
        return config
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise NetClassError(f"Cannot read net class rules: {exc}") from exc
    if data.get("schema_version") != SCHEMA_VERSION:
        raise NetClassError(
            f"Net class rules must declare schema_version: {SCHEMA_VERSION}."
        )

    copper = data.get("copper", {}) or {}
    config.default_oz = str(copper.get("default_oz", config.default_oz))
    config.layer = str(copper.get("layer", config.layer))
    config.rise_c = float(copper.get("rise_c", config.rise_c))
    config.margin.update({
        str(k): float(v) for k, v in (data.get("margin") or {}).items()
    })
    config.manufacturing_min_mm.update({
        str(k): float(v)
        for k, v in (data.get("manufacturing_min_mm") or {}).items()
    })
    config.clearance_mm.update({
        str(k): float(v) for k, v in (data.get("clearance_mm") or {}).items()
    })
    config.via.update({
        str(k): dict(v) for k, v in (data.get("via") or {}).items()
    })
    config.class_names.update({
        str(k): str(v) for k, v in (data.get("class_names") or {}).items()
    })
    config.name_hints = {
        str(k): [str(h) for h in v]
        for k, v in (data.get("name_hints") or {}).items()
    }
    return config


def classify_net(
    net_name: str,
    current_a: float | None = None,
    pin_names: list[str] | None = None,
    config: NetClassConfig | None = None,
) -> tuple[str, list[str], str]:
    """Classify one net. Returns (classification, evidence, status).

    Connectivity and pin functions are stronger evidence than the net name.
    A name-only match is NEEDS_REVIEW, never CONFIRMED.
    """
    config = config or NetClassConfig()
    hints = config.name_hints
    upper = net_name.upper()

    # Ground: a ground pin name is strong evidence.
    for pin_name in pin_names or []:
        pin_upper = pin_name.upper()
        if pin_upper in {"GND", "VSS", "AGND", "DGND", "PGND"}:
            return NC_GROUND, [f"pin {pin_name} is a ground pin"], STATUS_SUGGESTED
    if any(h in upper for h in hints.get("ground", [])):
        return NC_GROUND, ["ground net naming"], STATUS_NEEDS_REVIEW

    # Power: a power pin name is strong evidence.
    for pin_name in pin_names or []:
        pin_upper = pin_name.upper()
        if pin_upper in {"VCC", "VDD", "VIN", "VBUS", "VBAT"}:
            return NC_POWER, [f"pin {pin_name} is a power pin"], STATUS_SUGGESTED
    if any(h in upper for h in hints.get("power", [])):
        return NC_POWER, ["power net naming"], STATUS_NEEDS_REVIEW

    # High current: the current itself is the evidence.
    if current_a is not None and current_a >= HIGH_CURRENT_A:
        return (
            NC_HIGH_CURRENT,
            [f"design current {current_a:.2f} A"],
            STATUS_SUGGESTED,
        )

    # Differential pair naming.
    if any(h in upper for h in hints.get("differential", [])):
        return NC_DIFFERENTIAL, ["differential pair naming"], STATUS_NEEDS_REVIEW

    # Clock naming.
    if any(h in upper for h in hints.get("clock", [])):
        return NC_CLOCK, ["clock naming"], STATUS_NEEDS_REVIEW

    # Analog: an ADC input pin.
    for pin_name in pin_names or []:
        pin_upper = pin_name.upper()
        if pin_upper.startswith("AIN") or pin_upper.startswith("ADC"):
            return NC_ANALOG, [f"pin {pin_name} is an ADC input"], STATUS_SUGGESTED

    # Communication naming.
    if any(h in upper for h in hints.get("communication", [])):
        return NC_SIGNAL, ["communication naming"], STATUS_NEEDS_REVIEW

    # A net with a known current is a signal net with that current.
    if current_a is not None:
        return NC_SIGNAL, [f"design current {current_a:.2f} A"], STATUS_SUGGESTED

    return NC_UNKNOWN, ["no classification evidence"], STATUS_NOT_VERIFIED


def round_up_to_grid(value_mm: float, grid_mm: float = DESIGN_GRID_MM) -> float:
    """Round a width up to the design grid."""
    if value_mm <= 0:
        return 0.0
    steps = int(value_mm / grid_mm)
    if steps * grid_mm < value_mm - 1e-9:
        steps += 1
    return round(steps * grid_mm, 4)


def build_net_class(
    classification: str,
    nets: list[str],
    current_a: float | None,
    config: NetClassConfig,
    copper_oz: str | None = None,
) -> NetClassSpec:
    """Build one net class with its calculated and design widths."""
    if classification not in CLASSIFICATIONS:
        raise NetClassError(f"Unknown classification: {classification}")

    copper_oz = copper_oz or config.default_oz
    margin = config.margin.get(classification, 1.0)
    manufacturing_min = config.manufacturing_min_mm.get(classification, 0.15)
    clearance = config.clearance_mm.get(classification, 0.2)
    via = config.via.get(classification, {"diameter_mm": 0.6, "drill_mm": 0.3})

    spec = NetClassSpec(
        name=config.class_names.get(classification, classification.title()),
        classification=classification,
        nets=sorted(nets),
        current_a=current_a,
        copper_oz=copper_oz,
        layer=config.layer,
        rise_c=config.rise_c,
        manufacturing_min_mm=manufacturing_min,
        margin=margin,
        clearance_mm=clearance,
        via_diameter_mm=float(via.get("diameter_mm", 0.6)),
        via_drill_mm=float(via.get("drill_mm", 0.3)),
    )

    if current_a is None:
        # No current: the width cannot be computed. The manufacturing
        # minimum is the only width the engine can state.
        spec.design_width_mm = manufacturing_min
        spec.evidence.append("no design current: width not calculated")
        spec.status = STATUS_NOT_VERIFIED
        return spec

    sizing = width_for_current(
        current_a,
        rise_c=config.rise_c,
        copper_oz=copper_oz,
        layer=config.layer,
    )
    spec.calculated_min_mm = sizing.width_mm
    design = round_up_to_grid(sizing.width_mm * margin)
    spec.design_width_mm = max(design, manufacturing_min)
    spec.evidence.append(
        f"{current_a:.2f} A on {copper_oz} {config.layer} copper at "
        f"{config.rise_c:.0f} C rise needs {sizing.width_mm:.3f} mm"
    )
    spec.evidence.append(
        f"margin {margin:.2f} gives {design:.3f} mm, "
        f"manufacturing minimum {manufacturing_min:.3f} mm"
    )
    spec.status = STATUS_SUGGESTED
    return spec


def generate_net_classes(
    nets: list[str],
    net_currents: dict[str, float] | None = None,
    net_pin_names: dict[str, list[str]] | None = None,
    config: NetClassConfig | None = None,
    copper_oz: str | None = None,
) -> list[NetClassSpec]:
    """Generate one net class per classification present in the design.

    Nets with the same classification and the same current share a class;
    a net with a different current gets its own class so the width stays
    correct.
    """
    config = config or NetClassConfig()
    net_currents = net_currents or {}
    net_pin_names = net_pin_names or {}

    # Group nets by (classification, current).
    groups: dict[tuple[str, float | None], list[str]] = {}
    evidence_by_group: dict[tuple[str, float | None], list[str]] = {}
    status_by_group: dict[tuple[str, float | None], str] = {}

    for net in nets:
        current = net_currents.get(net)
        classification, evidence, status = classify_net(
            net, current, net_pin_names.get(net), config
        )
        key = (classification, current)
        groups.setdefault(key, []).append(net)
        evidence_by_group.setdefault(key, []).extend(evidence)
        # The weakest status wins for the group.
        previous = status_by_group.get(key)
        if previous is None or _status_rank(status) < _status_rank(previous):
            status_by_group[key] = status

    specs: list[NetClassSpec] = []
    for (classification, current), group_nets in sorted(
        groups.items(), key=lambda item: (item[0][0], item[0][1] or 0.0)
    ):
        spec = build_net_class(
            classification, group_nets, current, config, copper_oz
        )
        spec.evidence = sorted(set(spec.evidence + evidence_by_group[(classification, current)]))
        group_status = status_by_group[(classification, current)]
        if _status_rank(group_status) < _status_rank(spec.status):
            spec.status = group_status
        specs.append(spec)
    return specs


def _status_rank(status: str) -> int:
    """Lower rank is weaker: NOT_VERIFIED < NEEDS_REVIEW < SUGGESTED."""
    return {
        STATUS_NOT_VERIFIED: 0,
        STATUS_NEEDS_REVIEW: 1,
        STATUS_SUGGESTED: 2,
    }.get(status, 0)


def summarize(specs: list[NetClassSpec]) -> dict:
    """Count the generated classes by status."""
    counts: dict[str, int] = {}
    for spec in specs:
        counts[spec.status] = counts.get(spec.status, 0) + 1
    return {
        "schema_version": SCHEMA_VERSION,
        "class_count": len(specs),
        "net_count": sum(len(s.nets) for s in specs),
        "status_counts": counts,
        "classes": [s.to_dict() for s in specs],
    }
