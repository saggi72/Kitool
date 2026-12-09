"""Pick the demo placement that matches the reference boards and routes 100%.

Scores every variant on two goals:

  1. close pair ratio at least the reference mean (0.078)
  2. routing completion 100% with no new DRC violations

The best variant is copied over the final board.

Run with the project venv:
    python tests/demo_circuits/select_best_placement.py
"""
from __future__ import annotations

import json
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.autorouting import run_routing  # noqa: E402
from phase1.pcb.review.data_analyzer import analyze_pcb  # noqa: E402

KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
DEMOS = ("power_module", "control_module", "signal_module")
OUT = ROOT / "output" / "reference_analysis"


def close_ratio(pcb_path: Path) -> float:
    """Fraction of connected part pairs within 10 mm."""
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
    close = 0
    total = 0
    for ref, others in neighbours.items():
        x1, y1 = centres[ref]
        for other in others:
            if other <= ref:
                continue
            x2, y2 = centres[other]
            total += 1
            if ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5 <= 10.0:
                close += 1
    return close / total if total else 0.0


def route_score(board: Path, work: Path) -> tuple[int, float, int]:
    """Return (routed nets, completion percent, new DRC violations)."""
    output = work / (board.stem + "_probe.kicad_pcb")
    run = run_routing(
        board,
        output_pcb=output,
        kicad_cli=str(KICAD_CLI),
        step_mm=0.25,
        time_limit_s=120,
        validate=True,
    )
    new_violations = (
        run.validation.new_violation_count if run.validation else 0
    )
    try:
        output.unlink()
    except OSError:
        pass
    return len(run.result.routed_nets), run.result.completion_pct, new_violations


def main() -> int:
    reference = json.loads(
        (OUT / "reference_analysis.json").read_text(encoding="utf-8")
    )["boards"]
    similar = {
        name: data for name, data in reference.items()
        if 10 <= data["component_count"] <= 30
    }
    target = statistics.mean(
        d["close_pair_ratio"] for d in similar.values()
        if d["close_pair_ratio"] is not None
    )
    print(f"Reference close ratio target: {target:.3f}")
    print()

    work = HERE / "_select_work"
    work.mkdir(exist_ok=True)
    report = {"schema_version": 1, "target_close_ratio": round(target, 3),
              "demos": {}}
    for name in DEMOS:
        variants = sorted(HERE.glob(f"{name}_v*.kicad_pcb"))
        if not variants:
            print(f"{name}: no variants")
            continue
        print(f"=== {name} ===")
        best = None
        for variant in variants:
            ratio = close_ratio(variant)
            routed, pct, new_violations = route_score(variant, work)
            ok = pct == 100.0 and new_violations == 0
            print(
                f"  {variant.name}: close {ratio:.3f}, "
                f"routed {routed} ({pct:.0f}%), new DRC {new_violations}"
            )
            # Prefer a clean 100% route, then the highest close ratio.
            score = (1 if ok else 0, ratio, pct)
            if best is None or score > best[0]:
                best = (score, ratio, routed, pct, new_violations, variant)
        assert best is not None
        score, ratio, routed, pct, new_violations, variant = best
        target_board = HERE / f"{name}.kicad_pcb"
        shutil.copyfile(variant, target_board)
        variant_pro = variant.with_suffix(".kicad_pro")
        if variant_pro.is_file():
            shutil.copyfile(variant_pro, target_board.with_suffix(".kicad_pro"))
        report["demos"][name] = {
            "best_variant": variant.name,
            "close_pair_ratio": round(ratio, 3),
            "matches_reference": ratio >= target,
            "routed_nets": routed,
            "completion_pct": round(pct, 1),
            "new_drc_violations": new_violations,
        }
        print(
            f"  best: {variant.name} (close {ratio:.3f}, "
            f"{pct:.0f}%, DRC {new_violations})"
        )
        for other in variants:
            other.unlink()
            other_pro = other.with_suffix(".kicad_pro")
            if other_pro.is_file():
                other_pro.unlink()
    (OUT / "best_placement.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"wrote {OUT / 'best_placement.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
