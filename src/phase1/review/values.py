"""Passive value parsing (M10.2.C).

Parses KiCad value strings into numeric values with units. Handles common
formats such as 10K, 100nF, 22uF/25V, 5,1K and 4R7. Anything that cannot be
parsed returns None; values are never guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Multipliers for SI prefixes.
_PREFIX = {
    "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3,
    "": 1.0, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9,
}

# Unit suffixes mapped to a base unit.
_UNIT_KIND = {
    "F": "capacitance",
    "H": "inductance",
    "OHM": "resistance",
    "R": "resistance",
    "Ω": "resistance",
    "V": "voltage",
    "A": "current",
    "W": "power",
}

_NUMBER_RE = re.compile(r"^(\d+(?:[.,]\d+)?)")


@dataclass
class ParsedValue:
    raw: str
    value: float | None = None
    unit: str = ""
    kind: str = ""
    voltage_rating: float | None = None
    voltage_unit: str = ""
    parse_error: str = ""

    @property
    def ok(self) -> bool:
        return self.value is not None

    def to_dict(self) -> dict:
        return {
            "raw": self.raw,
            "value": self.value,
            "unit": self.unit,
            "kind": self.kind,
            "voltage_rating": self.voltage_rating,
            "voltage_unit": self.voltage_unit,
            "parse_error": self.parse_error,
        }


def _number(text: str) -> float | None:
    match = _NUMBER_RE.match(text)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", "."))
    except ValueError:
        return None


def _split_rating(text: str) -> tuple[str, str]:
    """Split '22uF/25V' into ('22uF', '25V')."""
    if "/" not in text:
        return text, ""
    main, _, rating = text.partition("/")
    return main.strip(), rating.strip()


def parse_value(raw: str, expected_kind: str = "") -> ParsedValue:
    """Parse a passive value string.

    expected_kind is one of capacitance, inductance, resistance, voltage,
    current or power. When empty the kind is inferred from the unit.
    """
    result = ParsedValue(raw=raw)
    if not raw or not raw.strip():
        result.parse_error = "empty value"
        return result

    text = raw.strip()
    # Reject strings with replacement characters (broken encoding).
    if "\ufffd" in text:
        result.parse_error = "value contains invalid characters"
        return result

    main, rating = _split_rating(text)

    # RKM notation: 4R7 = 4.7 ohm, 1K2 = 1.2 kohm, 2M2 = 2.2 Mohm.
    rkm = re.match(r"^(\d+)([RKM])(\d+)$", main)
    if rkm and expected_kind in ("", "resistance"):
        whole, marker, frac = rkm.groups()
        scale = {"R": 1.0, "K": 1e3, "M": 1e6}[marker]
        result.value = float(f"{whole}.{frac}") * scale
        result.unit = "OHM"
        result.kind = "resistance"
        if rating:
            rating_number = _number(rating)
            if rating_number is not None:
                result.voltage_rating = rating_number
                result.voltage_unit = rating[_NUMBER_RE.match(rating).end():].strip() or "V"
        return result

    number = _number(main)
    if number is None:
        result.parse_error = "no numeric value"
        return result

    # Determine prefix and unit from the remainder.
    remainder = main[_NUMBER_RE.match(main).end():].strip()
    prefix = ""
    unit = ""
    if remainder:
        if remainder[0] in _PREFIX:
            prefix = remainder[0]
            unit = remainder[1:]
        else:
            unit = remainder

    unit_upper = unit.upper()
    kind = _UNIT_KIND.get(unit_upper, "")

    # A bare K/M/G suffix on a resistance expectation means ohms.
    if not kind and expected_kind == "resistance" and prefix in ("k", "K", "M", "G"):
        kind = "resistance"
        unit = "OHM"
        unit_upper = "OHM"

    if not kind and expected_kind:
        kind = expected_kind
        if not unit:
            unit = {"capacitance": "F", "inductance": "H",
                    "resistance": "OHM"}.get(expected_kind, "")
            unit_upper = unit.upper()

    # A bare number with a resistance expectation is ohms.
    if not kind and expected_kind == "resistance":
        kind = "resistance"
        unit = "OHM"

    if not kind:
        result.parse_error = f"unknown unit {unit!r}"
        return result

    multiplier = _PREFIX.get(prefix, 1.0)
    result.value = number * multiplier
    result.unit = unit or {"capacitance": "F", "inductance": "H",
                           "resistance": "OHM"}.get(kind, "")
    result.kind = kind

    if rating:
        rating_number = _number(rating)
        if rating_number is not None:
            rating_unit = rating[_NUMBER_RE.match(rating).end():].strip()
            result.voltage_rating = rating_number
            result.voltage_unit = rating_unit or "V"
    return result


def parse_resistance(raw: str) -> ParsedValue:
    return parse_value(raw, "resistance")


def parse_capacitance(raw: str) -> ParsedValue:
    return parse_value(raw, "capacitance")


def parse_inductance(raw: str) -> ParsedValue:
    return parse_value(raw, "inductance")


def format_value(value: float, unit: str) -> str:
    """Format a numeric value with an SI prefix for display."""
    if value is None:
        return "UNKNOWN"
    for prefix, scale in (("G", 1e9), ("M", 1e6), ("k", 1e3), ("", 1.0),
                          ("m", 1e-3), ("u", 1e-6), ("n", 1e-9), ("p", 1e-12)):
        if abs(value) >= scale:
            return f"{value / scale:g}{prefix}{unit}"
    return f"{value:g}{unit}"
