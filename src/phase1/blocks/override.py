"""User override for functional block assignment (M22.1).

Lets the user assign, reassign, exclude, lock and reset the functional block
of a component. Overrides are stored in a project-level YAML file and applied
after the automatic classification, so the automatic result is never lost:
the override record keeps the original block next to the assigned one.

Priority (highest first):

  1. user lock        - nothing overwrites it
  2. user override    - only the user changes it
  3. automatic        - the M05 rule-based classification

A lock is a stronger override: the assignment is kept and the automatic
classification cannot replace it. An override without a lock is still
applied, but a later automatic run may replace it when the schematic
changes; the conflict is then reported, never silently dropped.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

SCHEMA_VERSION = 1

# Assignment sources, strongest first.
SOURCE_USER_LOCK = "user_lock"
SOURCE_USER_OVERRIDE = "user_override"
SOURCE_AUTOMATIC = "automatic"

SOURCES = {SOURCE_USER_LOCK, SOURCE_USER_OVERRIDE, SOURCE_AUTOMATIC}

# Override operations.
OP_ASSIGN = "assign"
OP_EXCLUDE = "exclude"
OP_LOCK = "lock"
OP_UNLOCK = "unlock"
OP_RESET = "reset"

OPERATIONS = {OP_ASSIGN, OP_EXCLUDE, OP_LOCK, OP_UNLOCK, OP_RESET}

# A component excluded from every block keeps this block id.
EXCLUDED_BLOCK = "EXCLUDED"


class OverrideError(ValueError):
    pass


@dataclass
class UserOverride:
    """One user decision about one component's functional block."""

    reference: str
    assigned_block: str
    original_block: str = ""
    source: str = SOURCE_USER_OVERRIDE
    locked: bool = False
    excluded: bool = False
    user_note: str = ""
    timestamp: str = ""
    evidence: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.reference:
            raise OverrideError("Override without a component reference.")
        if self.source not in SOURCES:
            raise OverrideError(f"Unknown override source: {self.source}")
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "assigned_block": self.assigned_block,
            "original_block": self.original_block,
            "source": self.source,
            "locked": self.locked,
            "excluded": self.excluded,
            "user_note": self.user_note,
            "timestamp": self.timestamp,
            "evidence": list(self.evidence),
        }


@dataclass
class OverrideSet:
    """All user overrides for one project."""

    overrides: dict[str, UserOverride] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def get(self, reference: str) -> UserOverride | None:
        return self.overrides.get(reference)

    def add(self, override: UserOverride) -> None:
        self.overrides[override.reference] = override

    def remove(self, reference: str) -> bool:
        return self.overrides.pop(reference, None) is not None

    def locked(self, reference: str) -> bool:
        override = self.overrides.get(reference)
        return bool(override and override.locked)

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "override_count": len(self.overrides),
            "overrides": [
                self.overrides[ref].to_dict()
                for ref in sorted(self.overrides)
            ],
        }


def load_overrides(path: Path | None) -> OverrideSet:
    """Load the override file. A missing file gives an empty set."""
    if path is None:
        return OverrideSet()
    path = Path(path)
    if not path.is_file():
        return OverrideSet()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise OverrideError(f"Cannot read override file: {exc}") from exc
    if not isinstance(data, dict):
        raise OverrideError("Override file must be a mapping.")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise OverrideError(
            f"Override file must declare schema_version: {SCHEMA_VERSION}."
        )
    result = OverrideSet()
    for entry in data.get("overrides", []) or []:
        if not isinstance(entry, dict):
            raise OverrideError("Override entry must be a mapping.")
        reference = str(entry.get("reference", "")).strip()
        if not reference:
            raise OverrideError("Override entry without a reference.")
        result.add(UserOverride(
            reference=reference,
            assigned_block=str(entry.get("assigned_block", "")),
            original_block=str(entry.get("original_block", "")),
            source=str(entry.get("source", SOURCE_USER_OVERRIDE)),
            locked=bool(entry.get("locked", False)),
            excluded=bool(entry.get("excluded", False)),
            user_note=str(entry.get("user_note", "")),
            timestamp=str(entry.get("timestamp", "")),
            evidence=[str(e) for e in entry.get("evidence", []) or []],
        ))
    return result


def save_overrides(overrides: OverrideSet, path: Path) -> Path:
    """Write the override file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(
            overrides.to_dict(), sort_keys=False, allow_unicode=True
        ),
        encoding="utf-8",
    )
    return path


def apply_overrides(assignments, overrides: OverrideSet, known_blocks=None):
    """Apply user overrides to the automatic block assignments.

    Returns (assignments, conflicts). A conflict is recorded, never silently
    dropped: the override is kept and the conflict explains why it may be
    stale (unknown component, unknown block, schematic change).

    ``known_blocks`` is the set of valid block ids; when given, an override
    to an unknown block is reported as a conflict but still applied, so the
    user sees the problem instead of losing the decision.
    """
    conflicts: list[dict] = []
    by_ref = {a.reference: a for a in assignments}

    for reference, override in sorted(overrides.overrides.items()):
        assignment = by_ref.get(reference)
        if assignment is None:
            conflicts.append({
                "reference": reference,
                "kind": "MISSING_COMPONENT",
                "message": (
                    f"Override for {reference} has no component in the "
                    "netlist; the override is kept."
                ),
            })
            continue

        if known_blocks is not None and override.assigned_block not in known_blocks:
            conflicts.append({
                "reference": reference,
                "kind": "UNKNOWN_BLOCK",
                "message": (
                    f"Override for {reference} targets unknown block "
                    f"{override.assigned_block}; the override is kept."
                ),
            })

        # A lock is never replaced by the automatic classification.
        if override.locked:
            assignment.primary_block = override.assigned_block
            assignment.secondary_blocks = []
            assignment.status = "USER_LOCKED"
            assignment.evidence = list(assignment.evidence) + [
                f"User lock: {override.assigned_block}"
                + (f" ({override.user_note})" if override.user_note else "")
            ]
            assignment.source = SOURCE_USER_LOCK
            assignment.locked = True
            continue

        # A plain override replaces the automatic result but keeps the
        # original block for the audit trail.
        if not override.original_block:
            override.original_block = assignment.primary_block
        assignment.primary_block = override.assigned_block
        assignment.secondary_blocks = []
        assignment.status = "USER_OVERRIDE"
        assignment.evidence = list(assignment.evidence) + [
            f"User override: {override.assigned_block}"
            + (f" ({override.user_note})" if override.user_note else "")
        ]
        assignment.source = SOURCE_USER_OVERRIDE
        assignment.locked = False

    return assignments, conflicts


def build_override(
    reference: str,
    assigned_block: str,
    operation: str = OP_ASSIGN,
    user_note: str = "",
    original_block: str = "",
) -> UserOverride:
    """Build one override from a CLI-style operation."""
    if operation not in OPERATIONS:
        raise OverrideError(f"Unknown override operation: {operation}")
    if operation == OP_EXCLUDE:
        return UserOverride(
            reference=reference,
            assigned_block=EXCLUDED_BLOCK,
            original_block=original_block,
            source=SOURCE_USER_OVERRIDE,
            excluded=True,
            user_note=user_note,
        )
    if operation == OP_LOCK:
        return UserOverride(
            reference=reference,
            assigned_block=assigned_block,
            original_block=original_block,
            source=SOURCE_USER_LOCK,
            locked=True,
            user_note=user_note,
        )
    return UserOverride(
        reference=reference,
        assigned_block=assigned_block,
        original_block=original_block,
        source=SOURCE_USER_OVERRIDE,
        user_note=user_note,
    )
