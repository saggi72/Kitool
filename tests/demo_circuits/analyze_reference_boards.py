"""Analyze placement patterns in the KiCad demo boards.

For each demo project with both a schematic and a PCB, this measures how the
real designer placed the parts:

  - component count and board size
  - mean and median distance between connected parts (nets)
  - how many parts sit within 10 mm of a part they share a net with
  - connector distance from the board edge

The numbers become the reference the demo generator is compared against.

Run with the project venv:
    python tests/demo_circuits/analyze_reference_boards.py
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

DEMOS_DIR = Path(r"C:\Program Files\KiCad\10.0\share\kicad\demos")
OUT = ROOT / "output" / "reference_analysis"


def _footprint_center(fp: dict) -> tuple[float, float] | None:
    x = fp.get("x_mm")
    y = fp.get("y_mm")
    if x is None or y is None:
        return None
    return float(x), float(y)


def analyze_board(pcb_path: Path) -> dict:
    model = analyze_pcb(pcb_path)
    board = model.board

    # Component centres.
    centres: dict[str, tuple[float, float]] = {}
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        centre = _footprint_center(fp)
        if ref and centre:
            centres[ref] = centre

    # Nets: reference -> set of references it shares a net with.
    # The model has no net list, so nets come from the pads.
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

    # Distance between connected parts.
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

    # Connector distance from the board edge.
    edge_distances = []
    bx = board.get("x_mm", 0.0)
    by = board.get("y_mm", 0.0)
    bw = board.get("width_mm", 0.0)
    bh = board.get("height_mm", 0.0)
    for fp in model.footprints:
        ref = str(fp.get("reference", ""))
        if not ref.upper().startswith(("J", "P", "CN", "CON")):
            continue
        centre = _footprint_center(fp)
        if not centre:
            continue
        x, y = centre
        edge_distances.append(min(
            abs(x - bx), abs(x - (bx + bw)),
            abs(y - by), abs(y - (by + bh)),
        ))

    return {
        "pcb": str(pcb_path),
        "component_count": len(centres),
        "board_mm": [round(bw, 1), round(bh, 1)],
        "connected_pairs": total_pairs,
        "mean_pair_distance_mm": (
            round(statistics.mean(distances), 2) if distances else None
        ),
        "median_pair_distance_mm": (
            round(statistics.median(distances), 2) if distances else None
        ),
        "close_pair_ratio": (
            round(close_pairs / total_pairs, 3) if total_pairs else None
        ),
        "connector_count": len(edge_distances),
        "connector_mean_edge_distance_mm": (
            round(statistics.mean(edge_distances), 2) if edge_distances else None
        ),
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"schema_version": 1, "boards": {}}
    for demo in sorted(DEMOS_DIR.iterdir()):
        if not demo.is_dir():
            continue
        pcb = next(demo.glob("*.kicad_pcb"), None)
        sch = next(demo.glob("*.kicad_sch"), None)
        if pcb is None or sch is None:
            continue
        try:
            data = analyze_board(pcb)
        except Exception as exc:  # one broken demo must not stop the run
            print(f"{demo.name}: FAILED - {exc}")
            continue
        report["boards"][demo.name] = data
        print(
            f"{demo.name}: {data['component_count']} parts, "
            f"board {data['board_mm']}, "
            f"mean pair distance {data['mean_pair_distance_mm']} mm, "
            f"close ratio {data['close_pair_ratio']}, "
            f"connector edge distance "
            f"{data['connector_mean_edge_distance_mm']} mm"
        )
    (OUT / "reference_analysis.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"wrote {OUT / 'reference_analysis.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
