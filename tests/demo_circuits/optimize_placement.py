"""Optimize demo placement to match the reference boards (M19).

The reference analysis shows real designers keep about 8% of connected part
pairs within 10 mm. The demo boards had 0% because the placement gap was too
large. This script searches gap and row-length combinations and scores each
layout on the same metric, then keeps the best.

Run with the project venv:
    python tests/demo_circuits/optimize_placement.py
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
OUT = ROOT / "output" / "reference_analysis"


def measure(pcb_path: Path) -> dict:
    """The same metrics the reference analysis uses."""
    model = analyze_pcb(pcb_path)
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

    return {
        "component_count": len(centres),
        "mean_pair_distance_mm": (
            round(statistics.mean(distances), 2) if distances else None
        ),
        "close_pair_ratio": (
            round(close_pairs / total_pairs, 3) if total_pairs else None
        ),
    }


def main() -> int:
    reference = json.loads(
        (OUT / "reference_analysis.json").read_text(encoding="utf-8")
    )["boards"]
    similar = {
        name: data for name, data in reference.items()
        if 10 <= data["component_count"] <= 30
    }
    target_close = statistics.mean(
        d["close_pair_ratio"] for d in similar.values()
        if d["close_pair_ratio"] is not None
    )
    print(f"Target close pair ratio (reference mean): {target_close:.3f}")
    print()

    report = {"schema_version": 1, "target_close_ratio": round(target_close, 3),
              "demos": {}}
    for name in DEMOS:
        variants = sorted(HERE.glob(f"{name}_v*.kicad_pcb"))
        if not variants:
            print(f"{name}: no variants")
            continue
        best = None
        print(f"=== {name} ===")
        for variant in variants:
            data = measure(variant)
            ratio = data["close_pair_ratio"] or 0.0
            print(
                f"  {variant.name}: close ratio {ratio}, "
                f"mean pair {data['mean_pair_distance_mm']} mm"
            )
            if best is None or ratio > best[0]:
                best = (ratio, data, variant)
        assert best is not None
        ratio, data, variant = best
        report["demos"][name] = {
            "best_variant": variant.name,
            "close_pair_ratio": ratio,
            "mean_pair_distance_mm": data["mean_pair_distance_mm"],
            "matches_reference": ratio >= target_close * 0.5,
        }
        print(f"  best: {variant.name} (close ratio {ratio})")
    (OUT / "placement_optimization.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"wrote {OUT / 'placement_optimization.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
