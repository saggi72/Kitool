from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from enum import Enum
from typing import Any


@dataclass
class LibPin:
    """Pin definition from a KiCad library part, as exported in the netlist."""

    number: str
    name: str = ""
    electrical_type: str = ""
    unit: str = ""


@dataclass
class LibPart:
    """Library part definition exported in the netlist <libparts> section."""

    library: str = ""
    part: str = ""
    description: str = ""
    docs: str = ""
    pins: list[LibPin] = field(default_factory=list)


@dataclass
class Pin:
    number: str
    name: str = ""
    electrical_type: str = ""
    net: str | None = None
    pin_function: str = ""
    pin_type: str = ""
    logic: dict[str, Any] = field(default_factory=dict)
    status: str = "UNKNOWN"
    status_basis: str = ""
    library_defined: bool = False
    unit: str = ""
    no_connect: bool = False


@dataclass
class Component:
    reference: str
    value: str = ""
    footprint: str = ""
    library_id: str = ""
    datasheet: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    properties: dict[str, str] = field(default_factory=dict)
    description: str = ""
    pins: list[Pin] = field(default_factory=list)
    block: str = "NEEDS_REVIEW"
    block_confidence: float = 0.0
    block_evidence: list[str] = field(default_factory=list)
    unit: str = ""
    units: list[str] = field(default_factory=list)
    pin_units: dict[str, list[str]] = field(default_factory=dict)
    uuid: str = ""
    sheet_path: str = ""
    sheet_path_tstamps: str = ""
    libpart_found: bool = False
    pin_definition_status: str = "MISSING"


@dataclass
class Net:
    code: str
    name: str
    nodes: list[dict[str, str]] = field(default_factory=list)


@dataclass
class Finding:
    rule_id: str
    severity: str
    message: str
    subject: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)
    status: str = "NOT_VERIFIED"


@dataclass
class CircuitInsight:
    """One evidence-backed conclusion about a circuit structure (M03)."""

    insight_id: str
    category: str
    kind: str
    components: list[str] = field(default_factory=list)
    nets: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    status: str = "NEEDS_REVIEW"


@dataclass
class CircuitRelationship:
    """Directed functional relationship between two components (M03)."""

    source: str
    target: str
    kind: str
    via_net: str = ""
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0


@dataclass
class ComponentAnalysis:
    """Aggregated functional roles for one component (M03)."""

    reference: str
    roles: list[str] = field(default_factory=list)
    primary_role: str = ""
    evidence: list[str] = field(default_factory=list)
    confidence: float = 0.0
    status: str = "NEEDS_REVIEW"


@dataclass
class NetlistData:
    """Everything parsed from one KiCad netlist XML export."""

    components: list[Component] = field(default_factory=list)
    nets: list[Net] = field(default_factory=list)
    unconnected_nets: list[Net] = field(default_factory=list)
    libparts: dict[str, LibPart] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    duplicate_references: list[str] = field(default_factory=list)
    orphan_net_nodes: list[dict[str, str]] = field(default_factory=list)


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def to_dict(obj: Any) -> Any:
    """Convert a dataclass instance to a JSON/YAML-friendly dict."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return _jsonable(asdict(obj))
    raise TypeError(f"Unsupported object: {type(obj)!r}")
