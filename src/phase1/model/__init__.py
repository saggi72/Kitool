"""Unified circuit model and consistency checking (M08)."""
from .consistency import build_conflict_records, check_consistency
from .unified import build_unified_model

__all__ = [
    "build_conflict_records",
    "build_unified_model",
    "check_consistency",
]
