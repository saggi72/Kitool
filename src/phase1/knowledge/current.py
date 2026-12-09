"""Datasheet current intelligence (M22.3).

Extracts current information from datasheet text and manages it as evidence.
This module reads and stores evidence; it never invents an electrical value.

The current types are kept apart because they mean different things:

  absolute_maximum  - the rating that destroys the part; never a design value
  recommended       - the operating range from the datasheet
  peak              - a short pulse rating; not a continuous design value
  continuous        - a steady-state rating
  supply            - the current the part itself draws
  output            - the current the part can deliver

A value is only usable as a design current when it is continuous or
recommended, the part number matches, and the user confirmed it. Everything
else stays NOT_VERIFIED.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Current types.
CURRENT_ABSOLUTE_MAX = "absolute_maximum"
CURRENT_RECOMMENDED = "recommended"
CURRENT_PEAK = "peak"
CURRENT_CONTINUOUS = "continuous"
CURRENT_SUPPLY = "supply"
CURRENT_OUTPUT = "output"

CURRENT_TYPES = {
    CURRENT_ABSOLUTE_MAX, CURRENT_RECOMMENDED, CURRENT_PEAK,
    CURRENT_CONTINUOUS, CURRENT_SUPPLY, CURRENT_OUTPUT,
}

# Types that may become a design current, strongest first.
DESIGN_CURRENT_TYPES = {CURRENT_CONTINUOUS, CURRENT_RECOMMENDED}

# Confidence levels.
CONFIDENCE_HIGH = "HIGH"
CONFIDENCE_MEDIUM = "MEDIUM"
CONFIDENCE_LOW = "LOW"
CONFIDENCE_UNVERIFIED = "UNVERIFIED"

CONFIDENCES = {
    CONFIDENCE_HIGH, CONFIDENCE_MEDIUM, CONFIDENCE_LOW, CONFIDENCE_UNVERIFIED,
}

# Validation statuses.
STATUS_CONFIRMED = "CONFIRMED"
STATUS_SUGGESTED = "SUGGESTED"
STATUS_NOT_VERIFIED = "NOT_VERIFIED"
STATUS_REJECTED = "REJECTED"

# Unit conversion to A.
_UNIT_TO_A = {
    "a": 1.0, "amp": 1.0, "amps": 1.0, "ampere": 1.0, "amperes": 1.0,
    "ma": 0.001, "milliamp": 0.001, "milliamps": 0.001,
    "ua": 1e-6, "µa": 1e-6, "microamp": 1e-6, "microamps": 1e-6,
}

# A line that mentions one of these words is about that current type.
_TYPE_HINTS = {
    CURRENT_ABSOLUTE_MAX: ("absolute maximum", "absolute max", "abs max"),
    CURRENT_RECOMMENDED: ("recommended operating", "recommended"),
    CURRENT_PEAK: ("peak", "pulsed", "pulse"),
    CURRENT_CONTINUOUS: ("continuous", "dc current", "steady"),
    CURRENT_SUPPLY: ("supply current", "quiescent", "operating current"),
    CURRENT_OUTPUT: ("output current", "load current"),
}

# A current value with a unit, e.g. "1.5 A", "250 mA", "800 µA".
_CURRENT_RE = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>m?A|µA|uA|mA|A|amps?|amperes?|"
    r"milliamps?|microamps?)\b",
    re.IGNORECASE,
)

# Min/Typ/Max markers.
_MIN_TYP_MAX = {
    "min": "min", "minimum": "min",
    "typ": "typ", "typical": "typ",
    "max": "max", "maximum": "max",
}


class DatasheetCurrentError(ValueError):
    pass


@dataclass
class CurrentEvidence:
    """One current value with its full provenance."""

    reference: str = ""
    manufacturer: str = ""
    part_number: str = ""
    current_type: str = CURRENT_CONTINUOUS
    value_a: float = 0.0
    unit: str = "A"
    operating_condition: str = ""
    min_typ_max: str = ""
    source_document: str = ""
    datasheet_revision: str = ""
    page: str = ""
    source_text: str = ""
    extraction_method: str = ""
    confidence: str = CONFIDENCE_UNVERIFIED
    validation_status: str = STATUS_NOT_VERIFIED
    user_confirmed: bool = False

    def __post_init__(self) -> None:
        if self.current_type not in CURRENT_TYPES:
            raise DatasheetCurrentError(
                f"Unknown current type: {self.current_type}"
            )
        if self.confidence not in CONFIDENCES:
            raise DatasheetCurrentError(
                f"Unknown confidence: {self.confidence}"
            )

    @property
    def usable_as_design_current(self) -> bool:
        """True only for a confirmed continuous or recommended value."""
        return (
            self.user_confirmed
            and self.validation_status == STATUS_CONFIRMED
            and self.current_type in DESIGN_CURRENT_TYPES
            and self.confidence in {CONFIDENCE_HIGH, CONFIDENCE_MEDIUM}
        )

    def to_dict(self) -> dict:
        return {
            "reference": self.reference,
            "manufacturer": self.manufacturer,
            "part_number": self.part_number,
            "current_type": self.current_type,
            "value_a": round(self.value_a, 6),
            "unit": self.unit,
            "operating_condition": self.operating_condition,
            "min_typ_max": self.min_typ_max,
            "source_document": self.source_document,
            "datasheet_revision": self.datasheet_revision,
            "page": self.page,
            "source_text": self.source_text,
            "extraction_method": self.extraction_method,
            "confidence": self.confidence,
            "validation_status": self.validation_status,
            "user_confirmed": self.user_confirmed,
            "usable_as_design_current": self.usable_as_design_current,
        }


def convert_to_a(value: float, unit: str) -> float:
    """Convert a current value to A. Unknown units raise."""
    key = unit.strip().lower()
    if key not in _UNIT_TO_A:
        raise DatasheetCurrentError(f"Unknown current unit: {unit}")
    return value * _UNIT_TO_A[key]


def _current_type_for_line(line: str) -> str | None:
    """Pick the current type a line talks about."""
    lower = line.lower()
    for current_type, hints in _TYPE_HINTS.items():
        if any(hint in lower for hint in hints):
            return current_type
    return None


def _min_typ_max_for_line(line: str) -> str:
    lower = line.lower()
    for word, marker in _MIN_TYP_MAX.items():
        if re.search(rf"\b{word}\b", lower):
            return marker
    return ""


def extract_currents_from_text(
    text: str,
    reference: str = "",
    part_number: str = "",
    source_document: str = "",
    page: str = "",
) -> list[CurrentEvidence]:
    """Extract current values from datasheet text.

    Every value keeps the line it came from. A value whose type cannot be
    determined stays UNVERIFIED: the extractor never guesses.
    """
    results: list[CurrentEvidence] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        current_type = _current_type_for_line(stripped)
        for match in _CURRENT_RE.finditer(stripped):
            try:
                value_a = convert_to_a(
                    float(match.group("value")), match.group("unit")
                )
            except DatasheetCurrentError:
                continue
            confidence = CONFIDENCE_UNVERIFIED
            if current_type is not None:
                confidence = CONFIDENCE_LOW
            results.append(CurrentEvidence(
                reference=reference,
                part_number=part_number,
                current_type=current_type or CURRENT_CONTINUOUS,
                value_a=value_a,
                unit=match.group("unit"),
                min_typ_max=_min_typ_max_for_line(stripped),
                source_document=source_document,
                page=page,
                source_text=stripped,
                extraction_method="text_regex",
                confidence=confidence,
            ))
    return results


def extract_pdf_currents(
    pdf_path: Path,
    reference: str = "",
    part_number: str = "",
) -> list[CurrentEvidence]:
    """Extract current values from a datasheet PDF.

    Uses pypdf when it is installed. A scanned PDF without a text layer
    gives no values: OCR is out of scope, so the result is empty rather
    than guessed.
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        return []
    path = Path(pdf_path)
    if not path.is_file():
        raise DatasheetCurrentError(f"Datasheet does not exist: {path}")
    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise DatasheetCurrentError(f"Cannot read datasheet PDF: {exc}") from exc

    results: list[CurrentEvidence] = []
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            continue
        results.extend(extract_currents_from_text(
            text,
            reference=reference,
            part_number=part_number,
            source_document=str(path),
            page=str(page_number),
        ))
    return results


def match_part_number(
    wanted: str,
    candidates: list[str],
) -> tuple[str | None, str]:
    """Match a part number against datasheet candidates.

    Returns (match, method). The methods, strongest first:

      exact     - the same string, case-insensitive
      alias     - the same string with the manufacturer prefix removed
      suffix    - the candidate starts with the wanted number (package
                  variant, e.g. LM2596S vs LM2596)
      family    - the wanted number starts with the candidate (device
                  family, e.g. LM2596 vs LM2596S-5)

    A fuzzy match is never returned: an uncertain match needs the user.
    """
    wanted_key = wanted.strip().upper()
    if not wanted_key:
        return None, "none"
    keys = [(c, c.strip().upper()) for c in candidates if c.strip()]

    for candidate, key in keys:
        if key == wanted_key:
            return candidate, "exact"

    # Alias: drop a manufacturer prefix such as "TI-" or "MCP-".
    for candidate, key in keys:
        if "-" in key and key.split("-", 1)[1] == wanted_key:
            return candidate, "alias"

    for candidate, key in keys:
        if key.startswith(wanted_key) and key != wanted_key:
            return candidate, "suffix"

    for candidate, key in keys:
        if wanted_key.startswith(key) and key != wanted_key:
            return candidate, "family"

    return None, "none"


def confirm_evidence(
    evidence: CurrentEvidence,
    user_confirmed: bool = True,
    confidence: str | None = None,
) -> CurrentEvidence:
    """Mark an evidence record as confirmed or rejected by the user.

    Only a confirmed continuous or recommended value becomes usable as a
    design current. An absolute maximum or a peak value stays unusable even
    when confirmed: it is the wrong kind of number for a track width.
    """
    evidence.user_confirmed = user_confirmed
    if confidence is not None:
        if confidence not in CONFIDENCES:
            raise DatasheetCurrentError(f"Unknown confidence: {confidence}")
        evidence.confidence = confidence
    if not user_confirmed:
        evidence.validation_status = STATUS_REJECTED
        return evidence
    if evidence.current_type not in DESIGN_CURRENT_TYPES:
        # Confirmed, but the wrong kind of current for a design value.
        evidence.validation_status = STATUS_SUGGESTED
        return evidence
    if evidence.confidence in {CONFIDENCE_HIGH, CONFIDENCE_MEDIUM}:
        evidence.validation_status = STATUS_CONFIRMED
    else:
        evidence.validation_status = STATUS_SUGGESTED
    return evidence


def design_currents(
    evidence: list[CurrentEvidence],
) -> dict[str, float]:
    """Design current per reference from the usable evidence.

    Only confirmed continuous or recommended values are used. When several
    usable values exist for one reference, the largest wins: the track must
    carry the worst case.
    """
    result: dict[str, float] = {}
    for record in evidence:
        if not record.usable_as_design_current or not record.reference:
            continue
        current = result.get(record.reference, 0.0)
        result[record.reference] = max(current, record.value_a)
    return result


def summarize(evidence: list[CurrentEvidence]) -> dict:
    """Count the evidence by type, confidence and status."""
    by_type: dict[str, int] = {}
    by_confidence: dict[str, int] = {}
    by_status: dict[str, int] = {}
    for record in evidence:
        by_type[record.current_type] = by_type.get(record.current_type, 0) + 1
        by_confidence[record.confidence] = (
            by_confidence.get(record.confidence, 0) + 1
        )
        by_status[record.validation_status] = (
            by_status.get(record.validation_status, 0) + 1
        )
    return {
        "schema_version": 1,
        "record_count": len(evidence),
        "usable_count": sum(
            1 for r in evidence if r.usable_as_design_current
        ),
        "by_type": by_type,
        "by_confidence": by_confidence,
        "by_status": by_status,
        "records": [r.to_dict() for r in evidence],
    }
