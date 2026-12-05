"""Component Knowledge model (M09.1.A).

Holds what is known about each component with an explicit provenance level.
Missing data stays UNKNOWN; nothing is filled in without a source.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .evidence import (
    DATASHEET_VERIFIED,
    LIBRARY_DERIVED,
    UNKNOWN,
    USER_DEFINED,
)


@dataclass
class Parameter:
    """One electrical parameter with value, unit and source."""

    name: str
    value: Any = None
    unit: str = ""
    source: str = ""
    provenance: str = UNKNOWN
    page: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "value": self.value,
            "unit": self.unit,
            "source": self.source,
            "provenance": self.provenance,
            "page": self.page,
        }


@dataclass
class ComponentKnowledge:
    reference: str
    value: str = ""
    manufacturer: str = ""
    part_number: str = ""
    category: str = ""
    functional_description: str = ""
    datasheet_reference: str = ""
    provenance: str = UNKNOWN
    electrical_characteristics: list[Parameter] = field(default_factory=list)
    absolute_maximum_ratings: list[Parameter] = field(default_factory=list)
    recommended_operating: list[Parameter] = field(default_factory=list)
    thermal_characteristics: list[Parameter] = field(default_factory=list)
    operating_modes: list[str] = field(default_factory=list)
    protection_features: list[str] = field(default_factory=list)
    pin_functions: dict[str, str] = field(default_factory=dict)
    evidence_ids: list[str] = field(default_factory=list)
    review_status: str = "NEEDS_REVIEW"

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "value": self.value,
            "manufacturer": self.manufacturer,
            "part_number": self.part_number,
            "category": self.category,
            "functional_description": self.functional_description,
            "datasheet_reference": self.datasheet_reference,
            "provenance": self.provenance,
            "electrical_characteristics": [p.to_dict() for p in self.electrical_characteristics],
            "absolute_maximum_ratings": [p.to_dict() for p in self.absolute_maximum_ratings],
            "recommended_operating": [p.to_dict() for p in self.recommended_operating],
            "thermal_characteristics": [p.to_dict() for p in self.thermal_characteristics],
            "operating_modes": list(self.operating_modes),
            "protection_features": list(self.protection_features),
            "pin_functions": dict(self.pin_functions),
            "evidence_ids": list(self.evidence_ids),
            "review_status": self.review_status,
        }


def build_component_knowledge(components, evidence_store) -> list[ComponentKnowledge]:
    """Build component knowledge from parser data only.

    Datasheet enrichment is applied later by knowledge.datasheet; without it the
    provenance is LIBRARY_DERIVED (from the KiCad library part) or UNKNOWN.
    """
    result: list[ComponentKnowledge] = []
    for comp in components:
        provenance = LIBRARY_DERIVED if comp.libpart_found else UNKNOWN
        evidence_id = evidence_store.add(
            kind="LIBRARY" if comp.libpart_found else "PARSER",
            source_module="kicad",
            source_object_id=comp.reference,
            description=(
                f"Component {comp.reference} ({comp.value}) parsed from the netlist"
                + (" with a library part definition." if comp.libpart_found
                   else " without a library part definition.")
            ),
            provenance=provenance,
            confidence=0.9 if comp.libpart_found else 0.5,
            requires_review=not comp.libpart_found,
            data={"library_id": comp.library_id, "footprint": comp.footprint},
        )
        knowledge = ComponentKnowledge(
            reference=comp.reference,
            value=comp.value,
            part_number=comp.value,
            datasheet_reference=comp.datasheet,
            provenance=provenance,
            pin_functions={
                p.number: (p.name or p.pin_function or "")
                for p in comp.pins
            },
            evidence_ids=[evidence_id],
            review_status="SUGGESTED" if comp.libpart_found else "NEEDS_REVIEW",
        )
        if comp.description:
            knowledge.functional_description = comp.description
        result.append(knowledge)
    return result


def apply_datasheet_entry(knowledge: ComponentKnowledge, entry: dict) -> None:
    """Merge a datasheet database entry into component knowledge.

    Only fields present in the entry are applied; nothing is invented.
    """
    knowledge.manufacturer = str(entry.get("manufacturer", knowledge.manufacturer))
    knowledge.part_number = str(entry.get("part_number", knowledge.part_number))
    knowledge.category = str(entry.get("category", knowledge.category))
    if entry.get("description"):
        knowledge.functional_description = str(entry["description"])
    if entry.get("datasheet"):
        knowledge.datasheet_reference = str(entry["datasheet"])

    def _params(key: str) -> list[Parameter]:
        params = []
        for item in entry.get(key, []) or []:
            if not isinstance(item, dict) or "name" not in item:
                continue
            params.append(Parameter(
                name=str(item["name"]),
                value=item.get("value"),
                unit=str(item.get("unit", "")),
                source=str(item.get("source", entry.get("datasheet", ""))),
                provenance=DATASHEET_VERIFIED,
                page=str(item.get("page", "")),
            ))
        return params

    knowledge.electrical_characteristics = _params("electrical_characteristics")
    knowledge.absolute_maximum_ratings = _params("absolute_maximum_ratings")
    knowledge.recommended_operating = _params("recommended_operating")
    knowledge.thermal_characteristics = _params("thermal_characteristics")
    knowledge.operating_modes = [str(m) for m in entry.get("operating_modes", []) or []]
    knowledge.protection_features = [
        str(f) for f in entry.get("protection_features", []) or []
    ]
    if entry.get("pin_functions"):
        knowledge.pin_functions.update(
            {str(k): str(v) for k, v in entry["pin_functions"].items()}
        )
    knowledge.provenance = DATASHEET_VERIFIED
    knowledge.review_status = "SUGGESTED"


def apply_user_entry(knowledge: ComponentKnowledge, entry: dict) -> None:
    """Merge a user-defined component database entry (lower priority than datasheet)."""
    if knowledge.provenance == DATASHEET_VERIFIED:
        return
    knowledge.manufacturer = str(entry.get("manufacturer", knowledge.manufacturer))
    knowledge.part_number = str(entry.get("part_number", knowledge.part_number))
    knowledge.category = str(entry.get("category", knowledge.category))
    if entry.get("description"):
        knowledge.functional_description = str(entry["description"])
    knowledge.provenance = USER_DEFINED
    knowledge.review_status = "SUGGESTED"
