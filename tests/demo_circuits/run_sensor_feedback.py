"""Run the M25 placement feedback on the sensor_module project.

Reads the PCB review findings, interprets them, generates placement
candidates, validates and ranks them, then writes the report.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from phase1.pcb.placement_feedback.controller import (  # noqa: E402
    run_placement_feedback,
)
from phase1.pcb.placement_feedback.finding_interpreter import (  # noqa: E402
    dependency_groups,
)
from phase1.pcb.placement_feedback.report import (  # noqa: E402
    write_feedback_output,
)
from phase1.pcb.review.data_analyzer import analyze_pcb  # noqa: E402
from phase1.pcb.review.findings import PCBFinding  # noqa: E402

PCB = ROOT / "output" / "sensor_module" / "routed_board.kicad_pcb"
REVIEW = (
    ROOT / "output" / "sensor_module_review" / "sensor_module"
    / "20261210T061315Z_68637596" / "pcb_review" / "engineering_findings.json"
)
OUT = ROOT / "output" / "sensor_module_placement_feedback"


def load_findings(path: Path) -> list:
    data = json.loads(path.read_text(encoding="utf-8"))
    findings = []
    for entry in data.get("findings", []):
        findings.append(PCBFinding(
            finding_id=entry["finding_id"],
            rule_id=entry["rule_id"],
            category=entry["category"],
            severity=entry["severity"],
            status=entry["status"],
            description=entry["description"],
            component=entry.get("component", ""),
            net=entry.get("net", ""),
            footprint=entry.get("footprint", ""),
            layer=entry.get("layer", ""),
            coordinates=entry.get("coordinates", {}),
            evidence=entry.get("evidence", []),
            rationale=entry.get("rationale", ""),
            recommended_action=entry.get("recommended_action", ""),
            confidence=entry.get("confidence", 0.0),
            verification_method=entry.get("verification_method", "NONE"),
            provenance=entry.get("provenance", ""),
        ))
    return findings


def main() -> None:
    model = analyze_pcb(PCB)
    findings = load_findings(REVIEW)
    print(f"PCB: {len(model.footprints)} footprints, "
          f"{model.track_count} tracks")
    print(f"Findings: {len(findings)}")

    all_refs = [
        str(fp.get("reference", "")) for fp in model.footprints
        if fp.get("reference")
    ]
    groups = dependency_groups(all_refs, model.footprints)
    groups = {g: m for g, m in groups.items() if len(m) >= 2}
    print(f"Dependency groups: {len(groups)}")

    result = run_placement_feedback(
        findings, model.footprints, model.board,
        groups=groups, pcb_path=PCB,
    )
    print()
    print(f"Execution: {result.execution_status}")
    print(f"Mode: {result.mode}")
    print(f"Feedbacks: {len(result.feedbacks)}")
    print(f"Generated: {len(result.generated_candidates)}")
    print(f"Rejected: {len(result.rejected_candidates)}")
    print(f"Pareto front: {result.pareto_front}")
    if result.selected_candidate is not None:
        sel = result.selected_candidate
        print(f"Selected: {sel.candidate_id} "
              f"({sel.component_reference}) "
              f"({sel.original_x_mm:.1f},{sel.original_y_mm:.1f}) -> "
              f"({sel.candidate_x_mm:.1f},{sel.candidate_y_mm:.1f})")
    print(f"Baseline dispersion: "
          f"{result.baseline_metrics.get('mean_dispersion_mm', 0.0)} mm")
    print(f"Optimized dispersion: "
          f"{result.optimized_metrics.get('mean_dispersion_mm', 0.0)} mm")
    print(f"Improved: {result.improvement_summary.get('improved', False)}")
    print(f"Stopping: {result.stopping_reason}")

    target = write_feedback_output(
        OUT, result, extra={"board": "sensor_module"}
    )
    print()
    print(f"Report: {target}")


if __name__ == "__main__":
    main()
