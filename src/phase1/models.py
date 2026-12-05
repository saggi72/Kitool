from dataclasses import dataclass, asdict, field
from typing import Any

@dataclass
class Pin:
    number: str
    name: str = ""
    electrical_type: str = ""
    net: str | None = None
    pin_function: str = ""
    pin_type: str = ""
    logic: dict[str, Any] = field(default_factory=dict)

@dataclass
class Component:
    reference: str
    value: str = ""
    footprint: str = ""
    library_id: str = ""
    datasheet: str = ""
    fields: dict[str, str] = field(default_factory=dict)
    pins: list[Pin] = field(default_factory=list)
    block: str = "NEEDS_REVIEW"
    block_confidence: float = 0.0
    block_evidence: list[str] = field(default_factory=list)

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

def to_dict(obj):
    if hasattr(obj, "__dataclass_fields__"):
        return asdict(obj)
    raise TypeError(f"Unsupported object: {type(obj)!r}")
