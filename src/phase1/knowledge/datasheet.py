"""Datasheet knowledge integration (M09.4).

Loads a component database (YAML/JSON) keyed by part number. Every parameter
keeps value, unit, source and page. Absolute maximum ratings are kept separate
from recommended operating conditions. Conflicting entries produce conflict
records instead of silently overwriting.

PDF extraction is optional: when pypdf is installed, text can be extracted, but
parameter parsing from free text is not attempted automatically.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .component import ComponentKnowledge, apply_datasheet_entry, apply_user_entry
from .evidence import DATASHEET_VERIFIED, USER_DEFINED


class DatasheetError(ValueError):
    pass


@dataclass
class DatasheetConflict:
    part_number: str
    field: str
    values: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    status: str = "NEEDS_REVIEW"

    def to_dict(self) -> dict:
        return {
            "part_number": self.part_number,
            "field": self.field,
            "values": list(self.values),
            "sources": list(self.sources),
            "status": self.status,
        }


@dataclass
class ComponentDatabase:
    entries: dict[str, dict] = field(default_factory=dict)
    source: str = ""
    version: int = 1

    def lookup(self, part_number: str) -> dict | None:
        if not part_number:
            return None
        key = part_number.strip().upper()
        for name, entry in self.entries.items():
            if name.strip().upper() == key:
                return entry
        return None


def load_component_database(path: Path | None) -> ComponentDatabase:
    """Load a component database from YAML or JSON."""
    if path is None:
        return ComponentDatabase()
    path = Path(path)
    if not path.is_file():
        raise DatasheetError(f"Component database does not exist: {path}")
    try:
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            data = json.loads(text)
        else:
            data = yaml.safe_load(text) or {}
    except (OSError, yaml.YAMLError, json.JSONDecodeError) as exc:
        raise DatasheetError(f"Cannot read component database: {exc}") from exc

    if not isinstance(data, dict):
        raise DatasheetError("Component database must be a mapping.")
    if data.get("schema_version") != 1:
        raise DatasheetError("Component database must declare schema_version: 1.")

    entries: dict[str, dict] = {}
    for entry in data.get("components", []):
        if not isinstance(entry, dict):
            raise DatasheetError("Component database entry must be a mapping.")
        part = str(entry.get("part_number", "")).strip()
        if not part:
            raise DatasheetError("Component database entry without part_number.")
        entries[part] = entry
    return ComponentDatabase(entries=entries, source=str(path.resolve()))


def enrich_components(
    knowledge: list[ComponentKnowledge],
    database: ComponentDatabase,
    user_database: ComponentDatabase | None = None,
) -> list[DatasheetConflict]:
    """Apply datasheet and user entries to component knowledge.

    Datasheet entries take priority over user entries. Conflicting values for
    the same part number across databases are reported, not merged silently.
    """
    conflicts: list[DatasheetConflict] = []
    for comp in knowledge:
        entry = database.lookup(comp.part_number) or database.lookup(comp.value)
        if entry is not None:
            apply_datasheet_entry(comp, entry)
            continue
        if user_database is not None:
            user_entry = user_database.lookup(comp.part_number) or user_database.lookup(comp.value)
            if user_entry is not None:
                apply_user_entry(comp, user_entry)

    # Detect conflicts between datasheet and user databases for the same part.
    if user_database is not None:
        for part, ds_entry in database.entries.items():
            user_entry = user_database.lookup(part)
            if user_entry is None:
                continue
            for field_name in ("manufacturer", "part_number", "category"):
                ds_value = str(ds_entry.get(field_name, "")).strip()
                user_value = str(user_entry.get(field_name, "")).strip()
                if ds_value and user_value and ds_value.upper() != user_value.upper():
                    conflicts.append(DatasheetConflict(
                        part_number=part,
                        field=field_name,
                        values=[ds_value, user_value],
                        sources=[database.source, user_database.source],
                    ))
    return conflicts


def extract_pdf_text(path: Path) -> str:
    """Extract text from a datasheet PDF when pypdf is available.

    Returns an empty string when pypdf is not installed; PDF support is
    optional and never required for the analysis pipeline.
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        reader = PdfReader(str(path))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        return ""


def datasheet_provenance(knowledge: list[ComponentKnowledge]) -> dict:
    """Summarize datasheet coverage across components."""
    total = len(knowledge)
    verified = sum(1 for k in knowledge if k.provenance == DATASHEET_VERIFIED)
    user = sum(1 for k in knowledge if k.provenance == USER_DEFINED)
    return {
        "schema_version": 1,
        "component_count": total,
        "datasheet_verified": verified,
        "user_defined": user,
        "without_datasheet": total - verified - user,
    }
