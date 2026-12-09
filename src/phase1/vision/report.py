"""Inspection reporting (M24.8).

Writes the vision inspection result as JSON, Markdown and HTML, plus the
annotated PNG. The report follows the Kitool finding contract: every
finding keeps its rule id, category, severity, status, evidence and
suggested action.

The report never hides a NOT_VERIFIED finding: an inspection that could
not check something says so, and the overall status reflects it.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import numpy as np
from PyQt6.QtGui import QImage

# The report files written into <out_dir>/vision/.
VISION_FILES = [
    "vision_inspection.json",
    "vision_inspection.md",
    "vision_inspection_report.html",
    "vision_annotated.png",
]

_STYLE = """
body { font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #222; }
h1 { border-bottom: 2px solid #444; padding-bottom: 6px; }
h2 { margin-top: 28px; border-bottom: 1px solid #bbb; }
table { border-collapse: collapse; margin: 8px 0; }
th, td { border: 1px solid #999; padding: 4px 8px; text-align: left; }
th { background: #eee; }
.metric { margin: 4px 0; }
.PASS { color: #1a7f37; font-weight: bold; }
.FAIL { color: #cf222e; font-weight: bold; }
.WARNING { color: #9a6700; font-weight: bold; }
.NOT_VERIFIED { color: #57606a; font-weight: bold; }
"""


def _esc(value) -> str:
    return html.escape(str(value))


def _finding_rows(findings) -> str:
    rows = []
    for finding in findings:
        rows.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td class=\"{}\">{}</td>"
            "<td>{}</td><td>{}</td></tr>".format(
                _esc(finding.rule_id),
                _esc(finding.category),
                _esc(finding.severity),
                _esc(finding.status),
                _esc(finding.status),
                _esc(finding.description),
                _esc("; ".join(finding.evidence)),
            )
        )
    return "".join(rows)


def _findings_table(findings) -> str:
    if not findings:
        return "<p>No findings.</p>"
    return (
        "<table><tr><th>Rule</th><th>Category</th><th>Severity</th>"
        "<th>Status</th><th>Description</th><th>Evidence</th></tr>"
        f"{_finding_rows(findings)}</table>"
    )


def write_vision_json(path: Path, inspection_result, extra: dict | None = None) -> None:
    """Write the inspection result as JSON."""
    data = inspection_result.to_dict()
    if extra:
        data.update(extra)
    Path(path).write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def write_vision_markdown(path: Path, inspection_result, extra: dict | None = None) -> None:
    """Write the inspection result as Markdown."""
    lines = [
        "# Vision Inspection Report (M24)",
        "",
        f"**Overall status:** {inspection_result.status}",
        "",
        "## Summary",
        "",
        f"- PASS: {inspection_result.pass_count}",
        f"- FAIL: {inspection_result.fail_count}",
        f"- WARNING: {inspection_result.warning_count}",
        f"- NOT_VERIFIED: {inspection_result.not_verified_count}",
        "",
    ]
    if extra:
        for key, value in extra.items():
            lines.append(f"- {key}: {value}")
        lines.append("")

    lines.extend([
        "## Findings",
        "",
        "| Rule | Category | Severity | Status | Description |",
        "|---|---|---|---|---|",
    ])
    for finding in inspection_result.findings:
        lines.append(
            f"| {finding.rule_id} | {finding.category} | {finding.severity} "
            f"| {finding.status} | {finding.description} |"
        )
    lines.extend([
        "",
        "## Limitations",
        "",
        "Rule-based visual inspection only. The image confirms or questions "
        "the KiCad data; it never replaces it. A NOT_VERIFIED finding means "
        "the image could not check the item.",
        "",
    ])
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def write_vision_html(path: Path, inspection_result, extra: dict | None = None) -> None:
    """Write the inspection result as a standalone HTML report."""
    extra_html = ""
    if extra:
        rows = "".join(
            f"<tr><td>{_esc(k)}</td><td>{_esc(v)}</td></tr>"
            for k, v in extra.items()
        )
        extra_html = f"<table><tr><th>Item</th><th>Value</th></tr>{rows}</table>"

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Vision Inspection Report</title><style>{_STYLE}</style></head><body>
<h1>Vision Inspection Report (M24)</h1>

<h2>1. Overall status</h2>
<div class="metric">Status: <b class="{_esc(inspection_result.status)}">{_esc(inspection_result.status)}</b></div>
<div class="metric">PASS: <b>{inspection_result.pass_count}</b></div>
<div class="metric">FAIL: <b>{inspection_result.fail_count}</b></div>
<div class="metric">WARNING: <b>{inspection_result.warning_count}</b></div>
<div class="metric">NOT_VERIFIED: <b>{inspection_result.not_verified_count}</b></div>

<h2>2. Input</h2>
{extra_html or "<p>No input metadata.</p>"}

<h2>3. Findings</h2>
{_findings_table(inspection_result.findings)}

<h2>4. Limitations</h2>
<p>Rule-based visual inspection only. The image confirms or questions the
KiCad data; it never replaces it. A NOT_VERIFIED finding means the image
could not check the item.</p>
</body></html>
"""
    Path(path).write_text(body, encoding="utf-8")


def save_annotated_png(path: Path, array: np.ndarray) -> None:
    """Save an annotated RGBA array as PNG through QImage."""
    if array.ndim == 2:
        array = np.stack([array] * 3 + [np.full_like(array, 255)], axis=2)
    if array.shape[2] == 3:
        alpha = np.full(array.shape[:2] + (1,), 255, dtype=np.uint8)
        array = np.concatenate([array, alpha], axis=2)
    height, width = array.shape[:2]
    contiguous = np.ascontiguousarray(array, dtype=np.uint8)
    image = QImage(
        contiguous.data, width, height, width * 4,
        QImage.Format.Format_RGBA8888,
    )
    if not image.save(str(path), "PNG"):
        raise OSError(f"Cannot save annotated image: {path}")


def write_vision_output(
    out_dir: Path,
    inspection_result,
    annotated_array: np.ndarray | None = None,
    extra: dict | None = None,
) -> Path:
    """Write the full M24 vision output set into <out_dir>/vision/."""
    target = Path(out_dir) / "vision"
    target.mkdir(parents=True, exist_ok=True)

    write_vision_json(target / "vision_inspection.json", inspection_result, extra)
    write_vision_markdown(target / "vision_inspection.md", inspection_result, extra)
    write_vision_html(
        target / "vision_inspection_report.html", inspection_result, extra
    )
    if annotated_array is not None:
        save_annotated_png(target / "vision_annotated.png", annotated_array)
    return target
