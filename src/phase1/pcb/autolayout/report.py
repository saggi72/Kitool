"""Auto-layout report generation (M14).

Writes the auto-layout output set into <analysis>/autolayout/ and an HTML
report with the solution, score breakdown, groups, zones and limitations.
"""
from __future__ import annotations

import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path

from ... import __version__
from ...report import write_json

AUTOLAYOUT_FILES = [
    "placement_components.json",
    "placement_groups.json",
    "functional_zones.json",
    "initial_placement.json",
    "optimization_result.json",
    "placement_solution.json",
    "candidate_ranking.json",
    "routing_estimation.json",
    "thermal_estimation.json",
    "export_validation.json",
    "autolayout_summary.json",
    "autolayout_report.html",
    "manifest.json",
]


def _fingerprint(path: Path | None) -> str:
    if path is None or not Path(path).is_file():
        return ""
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_autolayout_output(
    out_dir: Path,
    layout_result,
    pcb_path: Path | None = None,
    schematic_path: Path | None = None,
) -> Path:
    """Write the M14 output set into <out_dir>/autolayout/."""
    target = Path(out_dir) / "autolayout"
    target.mkdir(parents=True, exist_ok=True)

    write_json(target / "placement_components.json", {
        "schema_version": 1,
        "component_count": len(layout_result.components),
        "components": [c.to_dict() for c in layout_result.components],
    })
    write_json(target / "placement_groups.json", {
        "schema_version": 1,
        "group_count": len(layout_result.groups),
        "groups": [g.to_dict() for g in layout_result.groups],
    })
    write_json(target / "functional_zones.json", (
        layout_result.zones.to_dict() if layout_result.zones else {}
    ))
    write_json(target / "initial_placement.json", (
        layout_result.initial.to_dict() if layout_result.initial else {}
    ))
    write_json(target / "optimization_result.json", (
        layout_result.optimization.to_dict() if layout_result.optimization else {}
    ))
    write_json(target / "placement_solution.json", (
        layout_result.solutions[0].to_dict() if layout_result.solutions else {}
    ))
    write_json(target / "candidate_ranking.json", (
        layout_result.ranking.to_dict() if layout_result.ranking else {}
    ))
    solution = layout_result.solutions[0] if layout_result.solutions else None
    write_json(target / "routing_estimation.json", (
        solution.routing_estimation if solution else {}
    ))
    write_json(target / "thermal_estimation.json", (
        solution.thermal_estimation if solution else {}
    ))
    write_json(target / "export_validation.json", (
        layout_result.export.to_dict() if layout_result.export else {}
    ))
    write_json(target / "autolayout_summary.json", layout_result.to_dict())

    manifest = {
        "schema_version": 1,
        "engine_version": __version__,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "pcb_fingerprint": _fingerprint(pcb_path),
        "schematic_fingerprint": _fingerprint(schematic_path),
        "status": layout_result.status,
        "outputs": AUTOLAYOUT_FILES,
        "provenance": "m14 autolayout",
    }
    write_json(target / "manifest.json", manifest)
    write_autolayout_html(
        target / "autolayout_report.html",
        layout_result=layout_result,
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


def write_autolayout_html(path: Path, layout_result, manifest: dict) -> None:
    groups_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _esc(g.group_id), _esc(len(g.members)), _esc(g.anchor),
            _esc(g.mobility), _esc(g.priority),
        )
        for g in layout_result.groups
    )
    zones_rows = "".join(
        "<tr><td>{}</td><td>{:.1f} x {:.1f}</td><td>{}</td></tr>".format(
            _esc(z.zone_id), z.width_mm, z.height_mm, _esc(", ".join(z.groups)),
        )
        for z in (layout_result.zones.zones if layout_result.zones else [])
    )
    optimization = layout_result.optimization
    optimization_html = "<p>No optimization run.</p>"
    if optimization is not None:
        optimization_html = (
            f"<p>Iterations: <b>{optimization.iterations_run}</b> | "
            f"Accepted: <b>{optimization.accepted_moves}</b> | "
            f"Rejected: <b>{optimization.rejected_moves}</b> | "
            f"Elapsed: <b>{optimization.elapsed_s:.2f}s</b> | "
            f"Stopping: <b>{_esc(optimization.stopping_reason)}</b></p>"
            f"<p>Hard violations: <b>{optimization.best_score.hard_violations}</b> | "
            f"Soft score: <b>{optimization.best_score.total:.2f}</b></p>"
        )

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Auto-Layout Report</title><style>{_STYLE}</style></head><body>
<h1>PCB Auto-Layout Report (M14)</h1>

<h2>1. Overview</h2>
<div class="metric">Status: <b>{_esc(layout_result.status)}</b></div>
<div class="metric">Components: <b>{len(layout_result.components)}</b></div>
<div class="metric">Groups: <b>{len(layout_result.groups)}</b></div>
<div class="metric">Zones: <b>{len(layout_result.zones.zones) if layout_result.zones else 0}</b></div>
<div class="metric">Solutions: <b>{len(layout_result.solutions)}</b></div>

<h2>2. Optimization</h2>
{optimization_html}

<h2>3. Functional groups</h2>
<table><tr><th>Group</th><th>Members</th><th>Anchor</th><th>Mobility</th><th>Priority</th></tr>
{groups_rows}</table>

<h2>4. Functional zones</h2>
<table><tr><th>Zone</th><th>Size (mm)</th><th>Groups</th></tr>
{zones_rows}</table>

<h2>5. Ranking</h2>
<pre>{_esc(json.dumps(
    layout_result.ranking.to_dict() if layout_result.ranking else {}, indent=2
)[:3000])}</pre>

<h2>6. Export</h2>
<pre>{_esc(json.dumps(
    layout_result.export.to_dict() if layout_result.export else {}, indent=2
)[:2000])}</pre>

<h2>7. Limitations</h2>
<p>Placement optimization is heuristic (simulated annealing). It does not
claim a global optimum. Routing, impedance, crosstalk and junction temperature
are estimated or not verified. The source PCB is never modified; the optimized
board is written to a separate file. Hard constraint violations make a
candidate INVALID and it is never selected.</p>
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")
