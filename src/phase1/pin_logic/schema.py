"""Pin Logic schema definitions (M02).

Pin Logic adds functional meaning to pins. It never changes net assignment.
"""
from __future__ import annotations

from enum import Enum

SCHEMA_VERSION = 1


class PinRole(str, Enum):
    POWER_IN = "POWER_IN"
    POWER_OUT = "POWER_OUT"
    GROUND = "GROUND"
    DIGITAL_INPUT = "DIGITAL_INPUT"
    DIGITAL_OUTPUT = "DIGITAL_OUTPUT"
    DIGITAL_BIDIR = "DIGITAL_BIDIR"
    ANALOG_INPUT = "ANALOG_INPUT"
    ANALOG_OUTPUT = "ANALOG_OUTPUT"
    ANALOG_BIDIR = "ANALOG_BIDIR"
    BUS_IO = "BUS_IO"
    CLOCK = "CLOCK"
    RESET = "RESET"
    BOOT = "BOOT"
    DEBUG = "DEBUG"
    PASSIVE = "PASSIVE"
    NO_CONNECT = "NO_CONNECT"
    UNKNOWN = "UNKNOWN"


VALID_ROLES: frozenset[str] = frozenset(role.value for role in PinRole)
