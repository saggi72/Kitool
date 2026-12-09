"""Compare the demo board placement with the KiCad reference boards.

Reads the reference analysis and measures the same numbers on the three demo
boards, then reports how close the demo placement is to the real designers.

Run with the project venv:
    python tests/demo_circuits/compare_placement.py
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.review.data_analyzer import analyze_pcb  # noqa: E402

DEMOS = ("power_module", "control_module", "signal_module")
REFERENCE = ROOT / "output" / "reference_analysis" / "reference_analysis.json"
OUT = ROOT / "output" / "reference_analysis"


def measure(pcb_path: Path) -> dict:
    model = analyze_pcb(pcb_path)
    board = model.board
    centres: dict[str, tuple[float, float]] = {}
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        x, y = fp.get("x_mm"), fp.get("y_mm")
        if ref and x is not None and y is not None:
            centres[ref] = (float(x), float(y))

    net_members: dict[str, set[str]] = {}
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        if ref not in centres:
            continue
        for pad in fp.get("pads", []):
            net = str(pad.get("net", ""))
            if not net or net.startswith("unconnected-("):
                continue
            net_members.setdefault(net, set()).add(ref)

    neighbours: dict[str, set[str]] = {ref: set() for ref in centres}
    for refs in net_members.values():
        for ref in refs:
            neighbours[ref].update(r for r in refs if r != ref)

    distances = []
    close_pairs = 0
    total_pairs = 0
    for ref, others in neighbours.items():
        x1, y1 = centres[ref]
        for other in others:
            if other <= ref:
                continue
            x2, y2 = centres[other]
            distance = ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5
            distances.append(distance)
            total_pairs += 1
            if distance <= 10.0:
                close_pairs += 1

    edge_distances = []
    bx = board.get("x_mm", 0.0)
    by = board.get("y_mm", 0.0)
    bw = board.get("width_mm", 0.0)
    bh = board.get("height_mm", 0.0)
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        if not ref.upper().startswith(("J", "P", "CN", "CON")):
            continue
        x, y = fp.get("x_mm"), fp.get("y_mm")
        if x is None or y is None:
            continue
        edge_distances.append(min(
            abs(x - bx), abs(x - (bx + bw)),
            abs(y - by), abs(y - (by + bh)),
        ))

    return {
        "component_count": len(centres),
        "board_mm": [round(bw, 1), round(bh, 1)],
        "connected_pairs": total_pairs,
        "mean_pair_distance_mm": (
            round(statistics.mean(distances), 2) if distances else None
        ),
        "close_pair_ratio": (
            round(close_pairs / total_pairs, 3) if total_pairs else None
        ),
        "connector_mean_edge_distance_mm": (
            round(statistics.mean(edge_distances), 2) if edge_distances else None
        ),
    }


def main() -> int:
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))["boards"]
    # Reference boards of a similar size (10 to 30 parts).
    similar = {
        name: data for name, data in reference.items()
        if 10 <= data["component_count"] <= 30
    }
    ref_close = [
        d["close_pair_ratio"] for d in similar.values()
        if d["close_pair_ratio"] is not None
    ]
    ref_edge = [
        d["connector_mean_edge_distance_mm"] for d in similar.values()
        if d["connector_mean_edge_distance_mm"] is not None
    ]

    report = {
        "schema_version": 1,
        "reference_boards": sorted(similar),
        "reference_close_ratio_mean": round(statistics.mean(ref_close), 3),
        "reference_connector_edge_mean_mm": round(statistics.mean(ref_edge), 2),
        "demos": {},
    }
    print(f"Reference boards of similar size: {sorted(similar)}")
    print(f"  close pair ratio mean: {report['reference_close_ratio_mean']}")
    print(f"  connector edge distance mean: "
          f"{report['reference_connector_edge_mean_mm']} mm")
    print()
    for name in DEMOS:
        data = measure(HERE / f"{name}.kicad_pcb")
        report["demos"][name] = data
        print(
            f"{name}: {data['component_count']} parts, "
            f"board {data['board_mm']}, "
            f"mean pair {data['mean_pair_distance_mm']} mm, "
            f"close ratio {data['close_pair_ratio']}, "
            f"connector edge {data['connector_mean_edge_distance_mm']} mm"
        )
    (OUT / "placement_comparison.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"wrote {OUT / 'placement_comparison.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
