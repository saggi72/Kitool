"""Routing report generation (M15.17).

Writes the routing output set into <analysis>/autorouting/ and an HTML report
with statistics, failures and validation.
"""
from __future__ import annotations

import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path

from ... import __version__
from ...report import write_json

ROUTING_FILES = [
    "routing_result.json",
    "routing_statistics.json",
    "routing_failures.json",
    "routing_quality_report.json",
    "routing_validation_report.json",
    "routing_manifest.json",
    "routing_report.html",
]


def _fingerprint(path: Path | None) -> str:
    if path is None or not Path(path).is_file():
        return ""
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_routing_output(
    out_dir: Path,
    routing_result,
    pcb_path: Path | None = None,
    schematic_path: Path | None = None,
) -> Path:
    """Write the M15 output set into <out_dir>/autorouting/."""
    target = Path(out_dir) / "autorouting"
    target.mkdir(parents=True, exist_ok=True)

    result = routing_result.result
    write_json(target / "routing_result.json", routing_result.to_dict())
    write_json(target / "routing_statistics.json", {
        "schema_version": 1,
        "routed_count": len(result.routed_nets),
        "unrouted_count": len(result.unrouted_nets),
        "completion_pct": round(result.completion_pct, 2),
        "total_length_mm": round(result.total_length_mm, 3),
        "total_vias": result.total_vias,
        "elapsed_s": round(result.elapsed_s, 3),
    })
    failures = [
        {"net": c.net, "reason": c.reason}
        for c in result.candidates if c.status != "ROUTED"
    ]
    write_json(target / "routing_failures.json", {
        "schema_version": 1,
        "failure_count": len(failures),
        "failures": failures,
    })
    write_json(target / "routing_quality_report.json", {
        "schema_version": 1,
        "completion_pct": round(result.completion_pct, 2),
        "total_length_mm": round(result.total_length_mm, 3),
        "total_vias": result.total_vias,
        "candidates": [c.to_dict() for c in result.candidates],
    })
    write_json(target / "routing_validation_report.json", (
        routing_result.validation.to_dict() if routing_result.validation
        else {"schema_version": 1, "status": "NOT_RUN"}
    ))

    manifest = {
        "schema_version": 1,
        "engine_version": __version__,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "pcb_fingerprint": _fingerprint(pcb_path),
        "schematic_fingerprint": _fingerprint(schematic_path),
        "status": routing_result.status,
        "outputs": ROUTING_FILES,
        "provenance": "m15 autorouting",
    }
    write_json(target / "routing_manifest.json", manifest)
    write_routing_html(
        target / "routing_report.html",
        routing_result=routing_result,
        manifest=manifest,
    )
    return target


_STYLE = """
body{font-family:Arial,sans-serif;margin:32px;color:#20242a;max-width:1300px}
table{border-collapse:collapse;width:100%;margin-bottom:24px}
td,th{border:1px solid #ddd;padding:8px;text-align:left;vertical-align:top}
th{background:#f2f4f7}
.metric{display:inline-block;padding:12px;margin:6px;background:#f2f4f7;border-radius:6px}
h2{margin-top:32px;border-bottom:1px solid #ddd;padding-bottom:4px}
"""


def _esc(value) -> str:
    return html.escape(str(value))


def write_routing_html(path: Path, routing_result, manifest: dict) -> None:
    result = routing_result.result
    candidate_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(c.net), _esc(c.status), len(c.segments), len(c.vias),
            f"{c.length_mm:.1f}",
        )
        for c in result.candidates[:100]
    )
    validation = routing_result.validation
    validation_html = "<p>DRC not run.</p>"
    if validation is not None:
        validation_html = (
            f"<p>Status: <b>{_esc(validation.status)}</b> | "
            f"Violations: <b>{validation.violation_count}</b> | "
            f"Unconnected: <b>{validation.unconnected_count}</b></p>"
            f"<p>Baseline violations (source board): "
            f"<b>{validation.baseline_violation_count}</b> | "
            f"New violations from routing: "
            f"<b>{validation.new_violation_count}</b></p>"
        )

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Auto-Routing Report</title><style>{_STYLE}</style></head><body>
<h1>PCB Auto-Routing Report (M15)</h1>

<h2>1. Overview</h2>
<div class="metric">Status: <b>{_esc(routing_result.status)}</b></div>
<div class="metric">Routed: <b>{len(result.routed_nets)}</b></div>
<div class="metric">Unrouted: <b>{len(result.unrouted_nets)}</b></div>
<div class="metric">Completion: <b>{result.completion_pct:.1f}%</b></div>
<div class="metric">Length: <b>{result.total_length_mm:.1f} mm</b></div>
<div class="metric">Vias: <b>{result.total_vias}</b></div>
<div class="metric">Elapsed: <b>{result.elapsed_s:.2f}s</b></div>

<h2>2. DRC validation</h2>
{validation_html}

<h2>3. Candidates</h2>
<table><tr><th>Net</th><th>Status</th><th>Segments</th><th>Vias</th><th>Length (mm)</th></tr>
{candidate_rows}</table>

<h2>4. Limitations</h2>
<p>Routing uses A* on a uniform grid with layer transitions. Track width
always comes from the net class and is never reduced. Impedance, crosstalk and
differential pair matching are not verified. The source PCB is never modified;
the routed board is a separate file. DRC PASS is only reported when KiCad DRC
actually ran.</p>
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")
