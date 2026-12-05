"""Enumerations shared across the Phase 1 engine.

Values are plain strings so they serialize directly to JSON/YAML.
"""
from __future__ import annotations

from enum import Enum


class PinStatus(str, Enum):
    """Connection state of a component pin, limited by available source data."""

    CONNECTED = "CONNECTED"
    UNCONNECTED = "UNCONNECTED"
    UNKNOWN = "UNKNOWN"


class PinStatusBasis(str, Enum):
    """Why a pin received its status; kept as provenance for review."""

    NET_MEMBERSHIP = "NET_MEMBERSHIP"
    LIBPART_PIN_ABSENT_FROM_NETS = "LIBPART_PIN_ABSENT_FROM_NETS"
    MULTI_UNIT_AMBIGUOUS = "MULTI_UNIT_AMBIGUOUS"
    NO_LIBPART_DEFINITION = "NO_LIBPART_DEFINITION"
    UNCONNECTED_NET_MARKER = "UNCONNECTED_NET_MARKER"
    UNIT_NOT_PLACED = "UNIT_NOT_PLACED"
    PLACED_PIN_ABSENT_FROM_NETS = "PLACED_PIN_ABSENT_FROM_NETS"


class PinDefinitionStatus(str, Enum):
    """Completeness of the library pin definition for a component."""

    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    MISSING = "MISSING"
