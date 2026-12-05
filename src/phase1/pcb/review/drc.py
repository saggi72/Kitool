"""KiCad DRC integration (M13.10).

Runs `kicad-cli pcb drc --format json` on a copy of the board and normalizes
the result into PCB findings. The original KiCad type, severity and item
descriptions are kept so nothing is lost.

The board file is never modified: DRC runs on the source file read-only.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..review.findings import (
    CAT_DRC,
    CRITICAL,
    ERROR,
    FAIL,
    INFO,
    NEEDS_REVIEW,
    STATUS_INFO,
    STATUS_WARNING,
    WARNING,
    PCBFindingCollector,
    VERIFY_DRC,
)


class DRCError(RuntimeError):
    pass


@dataclass
class DRCItem:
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
class DRCViolation:
    type: str
    severity: str
    description: str
    items: list[DRCItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "type": self.type,
            "severity": self.severity,
            "description": self.description,
            "items": [i.to_dict() for i in self.items],
        }


@dataclass
class DRCReport:
    kicad_version: str = ""
    source: str = ""
    violations: list[DRCViolation] = field(default_factory=list)
    unconnected_items: list[DRCViolation] = field(default_factory=list)
    schematic_parity: list[DRCViolation] = field(default_factory=list)
    ignored_checks: list[dict] = field(default_factory=list)
    raw: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "kicad_version": self.kicad_version,
            "source": self.source,
            "violation_count": len(self.violations),
            "unconnected_count": len(self.unconnected_items),
            "parity_count": len(self.schematic_parity),
            "violations": [v.to_dict() for v in self.violations],
            "unconnected_items": [v.to_dict() for v in self.unconnected_items],
            "schematic_parity": [v.to_dict() for v in self.schematic_parity],
            "ignored_checks": list(self.ignored_checks),
        }


def find_kicad_cli(explicit: str | None = None) -> str:
    """Locate kicad-cli."""
    if explicit:
        path = Path(explicit)
        if path.is_file():
            return str(path)
        found = shutil.which(explicit)
        if found:
            return found
        raise DRCError(f"Cannot find kicad-cli: {explicit}")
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
    raise DRCError("kicad-cli not found. Install KiCad or pass kicad_cli.")


def _parse_violation(entry: dict) -> DRCViolation:
    items = []
    for item in entry.get("items", []) or []:
        pos = item.get("pos") or {}
        items.append(DRCItem(
            description=str(item.get("description", "")),
            x_mm=pos.get("x"),
            y_mm=pos.get("y"),
            uuid=str(item.get("uuid", "")),
        ))
    return DRCViolation(
        type=str(entry.get("type", "")),
        severity=str(entry.get("severity", "")),
        description=str(entry.get("description", "")),
        items=items,
    )


def run_kicad_drc(
    pcb_path: Path,
    kicad_cli: str | None = None,
    schematic_parity: bool = True,
    timeout: int = 600,
) -> DRCReport:
    """Run KiCad DRC and return the parsed report."""
    pcb_path = Path(pcb_path).resolve()
    if not pcb_path.is_file():
        raise DRCError(f"PCB file does not exist: {pcb_path}")
    exe = find_kicad_cli(kicad_cli)

    temp_dir = Path(tempfile.mkdtemp(prefix="m13_drc_"))
    output = temp_dir / "drc.json"
    cmd = [
        exe, "pcb", "drc",
        "--format", "json",
        "--severity-all",
        "--units", "mm",
        "-o", str(output),
    ]
    if schematic_parity:
        cmd.append("--schematic-parity")
    cmd.append(str(pcb_path))

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if not output.is_file():
            raise DRCError(
                f"DRC did not produce a report: {proc.stderr.strip()[:400]}"
            )
        try:
            data = json.loads(output.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise DRCError(f"DRC report is not valid JSON: {exc}") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    report = DRCReport(
        kicad_version=str(data.get("kicad_version", "")),
        source=str(data.get("source", "")),
        ignored_checks=list(data.get("ignored_checks", [])),
        raw=data,
    )
    report.violations = [_parse_violation(v) for v in data.get("violations", [])]
    report.unconnected_items = [
        _parse_violation(v) for v in data.get("unconnected_items", [])
    ]
    report.schematic_parity = [
        _parse_violation(v) for v in data.get("schematic_parity", [])
    ]
    return report


_SEVERITY_MAP = {
    "error": ERROR,
    "warning": WARNING,
    "exclusion": INFO,
}

_STATUS_MAP = {
    "error": FAIL,
    "warning": STATUS_WARNING,
    "exclusion": STATUS_INFO,
}


def drc_to_findings(report: DRCReport, collector: PCBFindingCollector) -> None:
    """Convert DRC violations into PCB findings."""
    for violation in report.violations:
        severity = _SEVERITY_MAP.get(violation.severity, WARNING)
        status = _STATUS_MAP.get(violation.severity, STATUS_WARNING)
        first = violation.items[0] if violation.items else DRCItem()
        collector.add(
            rule_id=f"DRC-{violation.type}",
            category=CAT_DRC,
            severity=severity,
            status=status,
            description=violation.description,
            subject=violation.type,
            coordinates={"x_mm": first.x_mm, "y_mm": first.y_mm},
            evidence=[item.description for item in violation.items],
            rationale=f"KiCad DRC reported a {violation.severity} violation.",
            verification_method=VERIFY_DRC,
            provenance=f"kicad-cli {report.kicad_version}",
            confidence=1.0,
        )

    for item in report.unconnected_items:
        collector.add(
            rule_id="DRC-unconnected",
            category=CAT_DRC,
            severity=ERROR,
            status=FAIL,
            description=item.description or "Unconnected item",
            subject="unconnected",
            evidence=[i.description for i in item.items],
            rationale="KiCad DRC reports an unconnected item.",
            verification_method=VERIFY_DRC,
            provenance=f"kicad-cli {report.kicad_version}",
            confidence=1.0,
        )

    for item in report.schematic_parity:
        collector.add(
            rule_id="DRC-parity",
            category=CAT_DRC,
            severity=WARNING,
            status=NEEDS_REVIEW,
            description=item.description or "Schematic parity issue",
            subject="parity",
            evidence=[i.description for i in item.items],
            rationale="PCB and schematic differ.",
            verification_method=VERIFY_DRC,
            provenance=f"kicad-cli {report.kicad_version}",
            confidence=1.0,
        )
