"""M25 benchmark: placement feedback pipeline on the demo boards.

Runs the full pipeline on the three demo boards and prints the metrics:
runtime, feedbacks, candidates, valid rate, rejected rate, baseline and
optimized dispersion.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.controller import (  # noqa: E402
    run_placement_feedback,
)
from phase1.pcb.placement_feedback.finding_interpreter import (  # noqa: E402
    dependency_groups,
)
from phase1.pcb.review.data_analyzer import analyze_pcb  # noqa: E402
from phase1.vision.models import VisualInspectionFinding  # noqa: E402

BOARDS = ["power_module", "control_module", "signal_module"]


def benchmark_board(name: str) -> dict:
    pcb = ROOT / "tests" / "demo_circuits" / f"{name}.kicad_pcb"
    if not pcb.is_file():
        return {"name": name, "status": "SKIPPED", "reason": "missing file"}

    started = time.perf_counter()
    model = analyze_pcb(pcb)
    movable = [
        fp for fp in model.footprints
        if not fp.get("locked") and fp.get("courtyard_w_mm")
    ]
    if not movable:
        return {"name": name, "status": "SKIPPED", "reason": "no movable fp"}

    reference = str(movable[0].get("reference", ""))
    finding = VisualInspectionFinding(
        rule_id="VIS-004", category="functional_region", severity="MINOR",
        status="WARNING", description="Synthetic region finding",
        components=[reference], confidence=0.7,
    )
    # Dependency groups from the shared signal nets give the baseline a
    # measurable grouping metric.
    all_refs = [
        str(fp.get("reference", "")) for fp in model.footprints
        if fp.get("reference")
    ]
    groups = dependency_groups(all_refs, model.footprints)
    groups = {
        group_id: members for group_id, members in groups.items()
        if len(members) >= 2
    }
    result = run_placement_feedback(
        [finding], model.footprints, model.board,
        groups=groups, pcb_path=pcb,
    )
    elapsed_ms = (time.perf_counter() - started) * 1000
    generated = len(result.generated_candidates)
    rejected = len(result.rejected_candidates)
    total = generated + rejected
    return {
        "name": name,
        "status": "OK",
        "footprints": len(model.footprints),
        "feedbacks": len(result.feedbacks),
        "generated": generated,
        "rejected": rejected,
        "valid_rate": round(generated / total, 3) if total else 0.0,
        "execution": result.execution_status,
        "baseline_mm": result.baseline_metrics.get("mean_dispersion_mm", 0.0),
        "optimized_mm": result.optimized_metrics.get("mean_dispersion_mm", 0.0),
        "improved": result.improvement_summary.get("improved", False),
        "pareto": len(result.pareto_front),
        "elapsed_ms": round(elapsed_ms, 1),
    }


def main() -> None:
    header = (
        f"{'board':<16} {'fp':>4} {'fb':>3} {'gen':>4} {'rej':>4} "
        f"{'valid%':>7} {'exec':<16} {'base_mm':>8} {'opt_mm':>8} "
        f"{'impr':>5} {'pareto':>6} {'ms':>8}"
    )
    print(header)
    results = []
    for name in BOARDS:
        result = benchmark_board(name)
        results.append(result)
        if result["status"] != "OK":
            print(f"{name:<16} {result['status']:<8} {result.get('reason', '')}")
            continue
        print(
            f"{result['name']:<16} {result['footprints']:>4} "
            f"{result['feedbacks']:>3} {result['generated']:>4} "
            f"{result['rejected']:>4} {result['valid_rate']:>7.1%} "
            f"{result['execution']:<16} {result['baseline_mm']:>8.2f} "
            f"{result['optimized_mm']:>8.2f} {str(result['improved']):>5} "
            f"{result['pareto']:>6} {result['elapsed_ms']:>8.0f}"
        )
    ok = [r for r in results if r["status"] == "OK"]
    if ok:
        print()
        print(
            f"Boards: {len(ok)} | "
            f"Mean runtime: {sum(r['elapsed_ms'] for r in ok) / len(ok):.0f} ms | "
            f"Mean valid rate: "
            f"{sum(r['valid_rate'] for r in ok) / len(ok):.1%}"
        )


if __name__ == "__main__":
    main()
