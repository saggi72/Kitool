"""Evidence records with traceability (M09).

Every knowledge conclusion points back to a source: parser data, library,
datasheet, engineering rule, or AI suggestion. Evidence IDs are stable so
findings, functions and AI reasoning can reference them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Provenance levels, strongest first.
DATASHEET_VERIFIED = "DATASHEET_VERIFIED"
LIBRARY_DERIVED = "LIBRARY_DERIVED"
USER_DEFINED = "USER_DEFINED"
RULE_INFERRED = "RULE_INFERRED"
AI_SUGGESTED = "AI_SUGGESTED"
UNKNOWN = "UNKNOWN"

PROVENANCE_LEVELS = {
    DATASHEET_VERIFIED, LIBRARY_DERIVED, USER_DEFINED,
    RULE_INFERRED, AI_SUGGESTED, UNKNOWN,
}

# Evidence kinds.
KIND_PARSER = "PARSER"
KIND_LIBRARY = "LIBRARY"
KIND_DATASHEET = "DATASHEET"
KIND_RULE = "RULE"
KIND_AI = "AI"
KIND_USER = "USER"


@dataclass
class EvidenceRecord:
    evidence_id: str
    kind: str
    source_module: str
    source_object_id: str
    description: str
    provenance: str = RULE_INFERRED
    confidence: float = 0.0
    requires_review: bool = False
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "evidence_id": self.evidence_id,
            "kind": self.kind,
            "source_module": self.source_module,
            "source_object_id": self.source_object_id,
            "description": self.description,
            "provenance": self.provenance,
            "confidence": round(self.confidence, 3),
            "requires_review": self.requires_review,
            "data": dict(self.data),
        }


class EvidenceStore:
    """Collects evidence records and assigns stable IDs."""

    def __init__(self) -> None:
        self._records: dict[str, EvidenceRecord] = {}

    def add(
        self,
        kind: str,
        source_module: str,
        source_object_id: str,
        description: str,
        provenance: str = RULE_INFERRED,
        confidence: float = 0.0,
        requires_review: bool = False,
        data: dict[str, Any] | None = None,
    ) -> str:
        base = f"EV-{kind}-{source_object_id}"
        evidence_id = base
        counter = 2
        while evidence_id in self._records:
            evidence_id = f"{base}-{counter}"
            counter += 1
        self._records[evidence_id] = EvidenceRecord(
            evidence_id=evidence_id,
            kind=kind,
            source_module=source_module,
            source_object_id=source_object_id,
            description=description,
            provenance=provenance,
            confidence=confidence,
            requires_review=requires_review,
            data=data or {},
        )
        return evidence_id

    def get(self, evidence_id: str) -> EvidenceRecord | None:
        return self._records.get(evidence_id)

    def all(self) -> list[EvidenceRecord]:
        return list(self._records.values())

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "record_count": len(self._records),
            "records": [r.to_dict() for r in self._records.values()],
        }
