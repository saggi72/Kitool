"""KiCad ERC integration (M16.1).

Runs `kicad-cli sch erc --format json` on the schematic and normalizes the
result into validation findings. The schematic file is never modified: ERC
runs on the source file read-only.

ERC violations are mapped onto the Phase 1 finding contract so they can be
merged with the rule-engine findings in the validation report.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..models import Finding


class ERCError(RuntimeError):
    pass


@dataclass
class ERCItem:
    description: str = ""
    x_mm: float | None = None
    y_mm: float | None = None
    uuid: str = ""

    def to_dict(self) -> dict:
        return {
            "description": self.description,
            "x_mm": self.x_mm,
            "y_mm": self.y_mm,
            "uuid": self.uuid,
        }


@dataclass
class ERCViolation:
    type: str = ""
    severity: str = ""
    description: str = ""
    sheet_path: str = ""
    items: list[ERCItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "severity": self.severity,
            "description": self.description,
            "sheet_path": self.sheet_path,
            "items": [item.to_dict() for item in self.items],
        }


@dataclass
class ERCReport:
    kicad_version: str = ""
    source: str = ""
    date: str = ""
    ignored_checks: list[dict] = field(default_factory=list)
    violations: list[ERCViolation] = field(default_factory=list)
    error_count: int = 0
    warning_count: int = 0
    exclusion_count: int = 0
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "kicad_version": self.kicad_version,
            "source": self.source,
            "date": self.date,
            "ignored_checks": list(self.ignored_checks),
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "exclusion_count": self.exclusion_count,
            "violation_count": len(self.violations),
            "violations": [v.to_dict() for v in self.violations],
        }


def find_kicad_cli(explicit: str | None = None) -> str:
    """Locate kicad-cli, falling back to the standard KiCad install dirs."""
    if explicit:
        path = Path(explicit)
        if path.is_file():
            return str(path)
        found = shutil.which(explicit)
        if found:
            return found
        raise ERCError(f"Cannot find kicad-cli: {explicit}")
    found = shutil.which("kicad-cli")
    if found:
        return found
    for base in (
        Path(r"C:\Program Files\KiCad"),
        Path(r"C:\Program Files (x86)\KiCad"),
    ):
        if base.is_dir():
            for version_dir in sorted(base.iterdir(), reverse=True):
                candidate = version_dir / "bin" / "kicad-cli.exe"
                if candidate.is_file():
                    return str(candidate)
    raise ERCError("kicad-cli not found. Install KiCad or pass kicad_cli.")


def _parse_violation(entry: dict, sheet_path: str) -> ERCViolation:
    items = []
    for item in entry.get("items", []) or []:
        pos = item.get("pos") or {}
        items.append(ERCItem(
            description=str(item.get("description", "")),
            x_mm=pos.get("x"),
            y_mm=pos.get("y"),
            uuid=str(item.get("uuid", "")),
        ))
    return ERCViolation(
        type=str(entry.get("type", "")),
        severity=str(entry.get("severity", "")),
        description=str(entry.get("description", "")),
        sheet_path=sheet_path,
        items=items,
    )


def run_kicad_erc(
    schematic_path: Path,
    kicad_cli: str | None = None,
    timeout: int = 300,
) -> ERCReport:
    """Run KiCad ERC and return the parsed report."""
    schematic_path = Path(schematic_path).resolve()
    if not schematic_path.is_file():
        raise ERCError(f"Schematic file does not exist: {schematic_path}")
    exe = find_kicad_cli(kicad_cli)

    temp_dir = Path(tempfile.mkdtemp(prefix="m16_erc_"))
    output = temp_dir / "erc.json"
    cmd = [
        exe, "sch", "erc",
        "--format", "json",
        "--severity-all",
        "--units", "mm",
        "-o", str(output),
        str(schematic_path),
    ]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if not output.is_file():
            raise ERCError(
                f"ERC did not produce a report: {proc.stderr.strip()[:400]}"
            )
        try:
            data = json.loads(output.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ERCError(f"ERC report is not valid JSON: {exc}") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    report = ERCReport(
        kicad_version=str(data.get("kicad_version", "")),
        source=str(data.get("source", "")),
        date=str(data.get("date", "")),
        ignored_checks=list(data.get("ignored_checks", [])),
        raw=data,
    )
    for sheet in data.get("sheets", []) or []:
        sheet_path = str(sheet.get("path", ""))
        for entry in sheet.get("violations", []) or []:
            report.violations.append(_parse_violation(entry, sheet_path))

    for violation in report.violations:
        severity = violation.severity.lower()
        if severity == "error":
            report.error_count += 1
        elif severity == "warning":
            report.warning_count += 1
        elif severity == "exclusion":
            report.exclusion_count += 1
    return report


_SEVERITY_MAP = {
    "error": "ERROR",
    "warning": "WARNING",
    "exclusion": "INFO",
}

_STATUS_MAP = {
    "error": "FAIL",
    "warning": "WARNING",
    "exclusion": "INFO",
}


def erc_to_findings(report: ERCReport) -> list[Finding]:
    """Convert ERC violations into Phase 1 findings."""
    findings: list[Finding] = []
    for violation in report.violations:
        severity = _SEVERITY_MAP.get(violation.severity.lower(), "WARNING")
        status = _STATUS_MAP.get(violation.severity.lower(), "WARNING")
        first = violation.items[0] if violation.items else ERCItem()
        findings.append(Finding(
            rule_id=f"ERC-{violation.type}",
            severity=severity,
            message=violation.description,
            subject=violation.type,
            evidence={
                "sheet_path": violation.sheet_path,
                "items": [item.description for item in violation.items],
                "x_mm": first.x_mm,
                "y_mm": first.y_mm,
            },
            status=status,
        ))
    return findings
