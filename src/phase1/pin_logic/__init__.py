"""Pin Logic package: schema, loader and validator (M02)."""
from .loader import PinLogicDocument, PinLogicError, load_pin_logic
from .schema import SCHEMA_VERSION, PinRole, VALID_ROLES
from .validator import (
    PinLogicIssue,
    PinLogicResult,
    apply_pin_logic,
    check_block_hint_conflicts,
)

__all__ = [
    "PinLogicDocument",
    "PinLogicError",
    "PinLogicIssue",
    "PinLogicResult",
    "PinRole",
    "SCHEMA_VERSION",
    "VALID_ROLES",
    "apply_pin_logic",
    "check_block_hint_conflicts",
    "load_pin_logic",
]
