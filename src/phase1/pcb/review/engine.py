"""Unified PCB design review engine (M13.11).

Runs every PCB review module, integrates KiCad DRC and produces a single
finding set with risk and recommendations. Modules are independent so new
checks can be added without touching the others.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..review.findings import PCBFindingCollector
from .connectivity import run_connectivity_review
from .data_analyzer import PCBAnalysisModel, analyze_pcb
from .dfm import run_dfm_review
from .drc import DRCReport, drc_to_findings, run_kicad_drc
from .placement import run_placement_review
from .power import run_power_review
from .routing import run_routing_review
from .signal import run_signal_review
from .thermal import run_thermal_review
from .track_sizing_review import run_track_sizing_review
from .zone_compliance import run_zone_review

# Review modules in execution order: (name, runner).
REVIEW_MODULES = [
    ("connectivity", run_connectivity_review),
    ("placement", run_placement_review),
    ("zone", run_zone_review),
    ("power", run_power_review),
    ("thermal", run_thermal_review),
    ("routing", run_routing_review),
    ("dfm", run_dfm_review),
    ("signal", run_signal_review),
]


@dataclass
class PCBReviewResult:
    model: PCBAnalysisModel | None = None
    findings: list = field(default_factory=list)
    drc_report: DRCReport | None = None
    module_findings: dict[str, int] = field(default_factory=dict)
    severity_counts: dict[str, int] = field(default_factory=dict)
    status_counts: dict[str, int] = field(default_factory=dict)
    ai_result: object = None

    @property
    def overall_status(self) -> str:
        statuses = set(self.status_counts)
        if "FAIL" in statuses:
            return "FAIL"
        if "WARNING" in statuses:
            return "WARNING"
        if "NEEDS_REVIEW" in statuses:
            return "NEEDS_REVIEW"
        if "NOT_VERIFIED" in statuses:
            return "NOT_VERIFIED"
        return "PASS"

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "overall_status": self.overall_status,
            "finding_count": len(self.findings),
            "severity_counts": dict(self.severity_counts),
            "status_counts": dict(self.status_counts),
            "module_findings": dict(self.module_findings),
            "drc_violations": (
                len(self.drc_report.violations) if self.drc_report else 0
            ),
            "ai_status": (
                self.ai_result.status if self.ai_result else "DISABLED"
            ),
        }


def run_pcb_review(
    pcb_path: Path,
    context=None,
    zones=None,
    groups=None,
    board=None,
    kicad_cli: str | None = None,
    run_drc: bool = True,
    net_currents: dict[str, float] | None = None,
    net_voltages: dict[str, float] | None = None,
    net_clearances: dict[str, float] | None = None,
    matched_length_nets: dict[str, float] | None = None,
    copper_oz: str | None = None,
    ai_config=None,
    ai_provider=None,
) -> PCBReviewResult:
    """Run the full PCB design review."""
    model = analyze_pcb(pcb_path)
    collector = PCBFindingCollector()
    module_findings: dict[str, int] = {}

    # Module-specific arguments.
    module_args = {
        "connectivity": (model, context, collector),
        "placement": (model, collector),
        "zone": (model, zones or [], groups or [], board or {}, collector),
        "power": (model, collector, net_currents),
        "thermal": (model, collector),
        "routing": (model, collector),
        "dfm": (model, collector),
        "signal": (model, collector),
    }

    for name, runner in REVIEW_MODULES:
        before = len(collector.all())
        runner(*module_args[name])
        module_findings[name] = len(collector.all()) - before

    # Track sizing (M21.1): IPC-2221B rules with their own category and IDs.
    before = len(collector.all())
    run_track_sizing_review(
        model,
        collector,
        net_currents=net_currents,
        net_voltages=net_voltages,
        net_clearances=net_clearances,
        matched_length_nets=matched_length_nets,
        copper_oz=copper_oz,
    )
    module_findings["track_sizing"] = len(collector.all()) - before

    # KiCad DRC integration.
    drc_report = None
    if run_drc:
        try:
            drc_report = run_kicad_drc(pcb_path, kicad_cli)
            before = len(collector.all())
            drc_to_findings(drc_report, collector)
            module_findings["kicad_drc"] = len(collector.all()) - before
        except Exception as exc:
            collector.add(
                rule_id="DRC-000",
                category="KICAD_DRC",
                severity="INFO",
                status="NOT_VERIFIED",
                description=f"KiCad DRC not run: {exc}",
                subject="drc",
                rationale="DRC could not be executed.",
                verification_method="NONE",
                provenance="m13",
                confidence=0.0,
            )
            module_findings["kicad_drc"] = 1

    findings = collector.all()

    # AI review.
    ai_result = None
    if ai_config is not None and ai_config.enabled:
        from .ai_review import build_pcb_review_payload, run_pcb_ai_review

        payload = build_pcb_review_payload(model, findings, drc_report)
        ai_result = run_pcb_ai_review(
            ai_config,
            payload,
            finding_ids={f.finding_id for f in findings},
            component_refs={str(fp.get("reference", "")) for fp in model.footprints},
            net_names=set(model.net_lengths()) | {z.net for z in model.zones},
            provider=ai_provider,
        )

    return PCBReviewResult(
        model=model,
        findings=findings,
        drc_report=drc_report,
        module_findings=module_findings,
        severity_counts=collector.counts(),
        status_counts=collector.status_counts(),
        ai_result=ai_result,
    )
