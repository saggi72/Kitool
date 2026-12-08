"""KiCad BOM export (M16.2).

Runs `kicad-cli sch export bom` and parses the CSV into structured rows.
The schematic file is never modified.

The default field set matches KiCad's own BOM dialog:
Reference, Value, Footprint, QUANTITY, DNP.
"""
from __future__ import annotations

import csv
import io
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .erc import find_kicad_cli


class BOMError(RuntimeError):
    pass


@dataclass
class BOMRow:
    references: list[str] = field(default_factory=list)
    value: str = ""
    footprint: str = ""
    quantity: int = 0
    dnp: bool = False
    fields: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "references": list(self.references),
            "value": self.value,
            "footprint": self.footprint,
            "quantity": self.quantity,
            "dnp": self.dnp,
            "fields": dict(self.fields),
        }


@dataclass
class BOMReport:
    source: str = ""
    rows: list[BOMRow] = field(default_factory=list)
    total_components: int = 0
    total_quantity: int = 0
    dnp_count: int = 0
    csv_text: str = ""

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "source": self.source,
            "row_count": len(self.rows),
            "total_components": self.total_components,
            "total_quantity": self.total_quantity,
            "dnp_count": self.dnp_count,
            "rows": [row.to_dict() for row in self.rows],
        }


def _split_references(text: str) -> list[str]:
    """Split a KiCad reference list such as 'R1,R2,R5-R7' into references."""
    refs: list[str] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            head, _, tail = part.partition("-")
            prefix = head.rstrip("0123456789")
            start = head[len(prefix):]
            end = tail[len(prefix):] if tail.startswith(prefix) else tail
            if prefix and start.isdigit() and end.isdigit():
                refs.extend(f"{prefix}{n}" for n in range(int(start), int(end) + 1))
                continue
        refs.append(part)
    return refs


def parse_bom_csv(text: str, source: str = "") -> BOMReport:
    """Parse a KiCad BOM CSV export into a BOMReport."""
    report = BOMReport(source=source, csv_text=text)
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return report
    # KiCad uses 'Refs'/'Qty' labels by default; accept the raw field names too.
    ref_key = next(
        (k for k in reader.fieldnames if k in ("Refs", "Reference", "References")),
        reader.fieldnames[0],
    )
    qty_key = next(
        (k for k in reader.fieldnames if k in ("Qty", "QUANTITY", "Quantity")),
        None,
    )
    for record in reader:
        row = BOMRow(
            references=_split_references(record.get(ref_key, "") or ""),
            value=(record.get("Value") or "").strip(),
            footprint=(record.get("Footprint") or "").strip(),
            dnp=(record.get("DNP") or "").strip().lower() in {"dnp", "yes", "true", "1"},
            fields={k: (v or "") for k, v in record.items() if k is not None},
        )
        if qty_key:
            try:
                row.quantity = int(record.get(qty_key) or 0)
            except ValueError:
                row.quantity = len(row.references)
        else:
            row.quantity = len(row.references)
        report.rows.append(row)
        report.total_components += len(row.references)
        report.total_quantity += row.quantity
        if row.dnp:
            report.dnp_count += len(row.references)
    return report


def run_kicad_bom(
    schematic_path: Path,
    kicad_cli: str | None = None,
    fields: str | None = None,
    labels: str | None = None,
    group_by: str | None = None,
    exclude_dnp: bool = False,
    timeout: int = 300,
) -> BOMReport:
    """Run `kicad-cli sch export bom` and parse the CSV output."""
    import tempfile

    schematic_path = Path(schematic_path).resolve()
    if not schematic_path.is_file():
        raise BOMError(f"Schematic file does not exist: {schematic_path}")
    exe = find_kicad_cli(kicad_cli)

    temp_dir = Path(tempfile.mkdtemp(prefix="m16_bom_"))
    output = temp_dir / "bom.csv"
    cmd = [exe, "sch", "export", "bom"]
    if fields:
        cmd.extend(["--fields", fields])
    if labels:
        cmd.extend(["--labels", labels])
    if group_by:
        cmd.extend(["--group-by", group_by])
    if exclude_dnp:
        cmd.append("--exclude-dnp")
    cmd.extend(["-o", str(output), str(schematic_path)])

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if proc.returncode != 0 or not output.is_file():
            raise BOMError(
                f"BOM export failed: "
                f"{proc.stderr.strip()[:400] or proc.stdout.strip()[:400]}"
            )
        text = output.read_text(encoding="utf-8-sig")
    finally:
        import shutil

        shutil.rmtree(temp_dir, ignore_errors=True)
    return parse_bom_csv(text, source=str(schematic_path))
