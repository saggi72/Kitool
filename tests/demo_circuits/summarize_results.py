"""Summarize the demo flow results into one Markdown report.

Reads the structured output written by ``phase1 flow`` for the three demo
circuits and writes ``RESULTS.md`` next to this script.

Run:
    python tests/demo_circuits/summarize_results.py output
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMOS = ("power_module", "control_module", "signal_module")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _analysis_dir(demo_dir: Path) -> Path | None:
    """Find the timestamped analysis directory under output/<demo>/<demo>/."""
    nested = demo_dir / demo_dir.name
    if not nested.is_dir():
        return None
    candidates = sorted(p for p in nested.iterdir() if p.is_dir())
    return candidates[-1] if candidates else None


def _erc_summary(demo_dir: Path) -> dict:
    path = demo_dir / "erc_report.json"
    if not path.is_file():
        return {}
    data = _load(path)
    return {
        "errors": data.get("error_count", 0),
        "warnings": data.get("warning_count", 0),
        "violations": data.get("violation_count", 0),
        "kicad": data.get("kicad_version", ""),
    }


def _bom_summary(demo_dir: Path) -> dict:
    path = demo_dir / "bom.csv"
    if not path.is_file():
        return {}
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return {"rows": max(len(lines) - 1, 0)}


def _analysis_summary(analysis: Path) -> dict:
    summary: dict = {}
    model = analysis / "circuit_model.json"
    if model.is_file():
        data = _load(model)
        summary["components"] = len(data.get("components", []))
    graph = analysis / "connectivity_graph.json"
    if graph.is_file():
        data = _load(graph)
        summary["nets"] = len([
            n for n in data.get("nodes", []) if n.get("type") == "net"
        ])
        summary["edges"] = data.get("edge_count", 0)
    blocks = analysis / "functional_blocks.json"
    if blocks.is_file():
        data = _load(blocks)
        summary["blocks"] = [
            b.get("block_id", "") for b in data.get("blocks", [])
        ]
    topology = analysis / "understanding" / "topology_analysis.json"
    if topology.is_file():
        data = _load(topology)
        summary["topologies"] = [
            f"{m.get('topology_id', '')} ({m.get('status', '')})"
            for m in data.get("matches", [])
        ]
    validation = analysis / "validation_report.json"
    if validation.is_file():
        data = _load(validation)
        summary["validation_status"] = data.get("status", "")
        summary["findings"] = len(data.get("findings", []))
        summary["erc_findings"] = len([
            f for f in data.get("findings", [])
            if str(f.get("rule_id", "")).startswith("ERC-")
        ])
    review = analysis / "review" / "design_review.json"
    if review.is_file():
        data = _load(review)
        summary["review_findings"] = data.get("finding_count", 0)
        summary["overall_risk"] = data.get("overall_risk", "")
    return summary


def build_report(output_dir: Path) -> str:
    lines = [
        "# Kết quả chạy 3 mạch demo",
        "",
        "Báo cáo tổng hợp kết quả `phase1 flow` trên ba mạch demo: mạch công suất,",
        "mạch điều khiển và mạch tín hiệu. Sinh tự động bởi",
        "`tests/demo_circuits/summarize_results.py`.",
        "",
        "| Mạch | ERC lỗi | ERC cảnh báo | BOM | Linh kiện | Net | Validation |",
        "|---|---|---|---|---|---|---|",
    ]
    details: list[str] = []
    for name in DEMOS:
        demo_dir = output_dir / name
        erc = _erc_summary(demo_dir)
        bom = _bom_summary(demo_dir)
        analysis = _analysis_dir(demo_dir)
        info = _analysis_summary(analysis) if analysis else {}
        lines.append(
            f"| `{name}` | {erc.get('errors', '-')} | {erc.get('warnings', '-')} "
            f"| {bom.get('rows', '-')} rows | {info.get('components', '-')} "
            f"| {info.get('nets', '-')} | {info.get('validation_status', '-')} |"
        )
        if analysis:
            details.append(f"\n## {name}\n")
            details.append(f"- Thư mục kết quả: `{analysis}`")
            if erc:
                details.append(
                    f"- ERC: {erc['errors']} lỗi, {erc['warnings']} cảnh báo "
                    f"({erc['violations']} vi phạm, KiCad {erc['kicad']})"
                )
            if info.get("blocks"):
                details.append(
                    "- Khối chức năng: "
                    + ", ".join(f"`{b}`" for b in info["blocks"])
                )
            if info.get("topologies"):
                details.append(
                    "- Topology nhận diện: " + ", ".join(info["topologies"])
                )
            if info.get("validation_status"):
                details.append(
                    f"- Validation: {info['validation_status']} "
                    f"({info.get('findings', 0)} findings, "
                    f"{info.get('erc_findings', 0)} từ ERC)"
                )
            if info.get("review_findings") is not None:
                details.append(
                    f"- Review thiết kế: {info['review_findings']} findings, "
                    f"rủi ro tổng thể: {info.get('overall_risk', '-')}"
                )
    return "\n".join(lines) + "\n" + "\n".join(details) + "\n"


def main(argv: list[str]) -> int:
    output_dir = Path(argv[1]) if len(argv) > 1 else HERE.parent.parent / "output"
    if not output_dir.is_dir():
        print(f"Output directory not found: {output_dir}")
        return 1
    report = build_report(output_dir)
    target = HERE / "RESULTS.md"
    target.write_text(report, encoding="utf-8")
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
