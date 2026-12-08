"""End-to-end KiCad flow (M16.3).

One command drives the whole schematic-to-routed-PCB chain:

  1. ERC on the schematic (kicad-cli sch erc).
  2. BOM export (kicad-cli sch export bom).
  3. Phase 1 analysis pipeline (netlist, topology, blocks, review).
  4. PCB layout preparation (M12) when a .kicad_pcb exists.
  5. Auto-layout (M14) when requested.
  6. Auto-routing (M15) on the placed board.
  7. Optional: open the result in KiCad (eeschema / pcbnew).

Every step records its own status; a failure in an optional step does not
abort the flow. The source schematic and PCB files are never modified.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .bom import BOMReport, run_kicad_bom
from .erc import ERCReport, erc_to_findings, run_kicad_erc

PENDING = "PENDING"
COMPLETED = "COMPLETED"
FAILED = "FAILED"
SKIPPED = "SKIPPED"


@dataclass
class FlowStep:
    name: str
    status: str = PENDING
    error: str = ""
    output: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "error": self.error,
            "output": self.output,
        }


@dataclass
class FlowResult:
    status: str = COMPLETED
    steps: list[FlowStep] = field(default_factory=list)
    erc: ERCReport | None = None
    bom: BOMReport | None = None
    analysis_dir: str = ""
    layout_pcb: str = ""
    routed_pcb: str = ""
    reason: str = ""

    def step(self, name: str) -> FlowStep | None:
        return next((s for s in self.steps if s.name == name), None)

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "reason": self.reason,
            "steps": [s.to_dict() for s in self.steps],
            "erc": self.erc.to_dict() if self.erc else None,
            "bom": self.bom.to_dict() if self.bom else None,
            "analysis_dir": self.analysis_dir,
            "layout_pcb": self.layout_pcb,
            "routed_pcb": self.routed_pcb,
        }


def _run_step(result: FlowResult, name: str, func, required: bool = False):
    """Run one flow step, recording status. Returns the step output or None."""
    step = FlowStep(name=name)
    result.steps.append(step)
    try:
        output = func()
    except Exception as exc:  # step isolation: optional steps never abort
        step.status = FAILED
        step.error = f"{type(exc).__name__}: {exc}"
        if required:
            result.status = FAILED
            result.reason = f"{name} failed: {step.error}"
        return None
    step.status = COMPLETED
    if isinstance(output, (str, Path)):
        step.output = str(output)
    return output


def open_in_kicad(path: Path, tool: str = "pcbnew") -> bool:
    """Open a file in KiCad's editor (eeschema or pcbnew).

    Returns True when the editor was launched. The editor runs detached so the
    CLI returns immediately.
    """
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"File does not exist: {path}")

    exe_name = "eeschema.exe" if tool == "eeschema" else "pcbnew.exe"
    candidates: list[Path] = []
    found = shutil.which(exe_name)
    if found:
        candidates.append(Path(found))
    for base in (
        Path(r"C:\Program Files\KiCad"),
        Path(r"C:\Program Files (x86)\KiCad"),
    ):
        if base.is_dir():
            for version_dir in sorted(base.iterdir(), reverse=True):
                candidate = version_dir / "bin" / exe_name
                if candidate.is_file():
                    candidates.append(candidate)
    if not candidates:
        raise FileNotFoundError(f"{exe_name} not found. Install KiCad.")

    exe = candidates[0]
    if sys.platform == "win32":
        # Detach so the CLI does not wait for the editor to close.
        subprocess.Popen(
            [str(exe), str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
        )
    else:
        subprocess.Popen(
            [str(exe), str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    return True


def run_flow(
    schematic: Path,
    out_dir: Path,
    pcb_path: Path | None = None,
    kicad_cli: str | None = None,
    run_erc: bool = True,
    run_bom: bool = True,
    run_analysis: bool = True,
    run_autolayout: bool = False,
    run_routing: bool = False,
    autolayout_iterations: int = 2000,
    autolayout_seed: int = 42,
    routing_step_mm: float = 1.0,
    routing_max_nets: int | None = None,
    routing_time_limit_s: float = 120.0,
    open_when_done: bool = False,
    project_name: str = "",
) -> FlowResult:
    """Run the full schematic-to-PCB flow."""
    schematic = Path(schematic).resolve()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = FlowResult()

    # 1. ERC.
    if run_erc:
        def _erc():
            report = run_kicad_erc(schematic, kicad_cli)
            result.erc = report
            target = out_dir / "erc_report.json"
            target.write_text(
                json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            return target

        _run_step(result, "erc", _erc)
    else:
        result.steps.append(FlowStep(name="erc", status=SKIPPED))

    # 2. BOM.
    if run_bom:
        def _bom():
            report = run_kicad_bom(schematic, kicad_cli)
            result.bom = report
            target = out_dir / "bom.csv"
            target.write_text(report.csv_text, encoding="utf-8")
            return target

        _run_step(result, "bom", _bom)
    else:
        result.steps.append(FlowStep(name="bom", status=SKIPPED))

    # 3. Phase 1 analysis pipeline.
    analysis_ctx = None
    if run_analysis:
        def _analysis():
            nonlocal analysis_ctx
            from ..orchestration import AnalysisOptions, run_pipeline
            from ..reporting.output import write_structured_output

            options = AnalysisOptions(
                out_dir=out_dir,
                kicad_cli=kicad_cli,
                project_name=project_name,
                pcb_path=pcb_path,
                enable_understanding=True,
                enable_review=True,
                enable_layout=pcb_path is not None,
                enable_pcb_review=pcb_path is not None,
            )
            analysis_result, ctx, runner = run_pipeline(schematic, options)
            analysis_ctx = ctx
            analysis_dir = write_structured_output(
                ctx, analysis_result, runner, out_dir
            )
            result.analysis_dir = str(analysis_dir)

            # Merge ERC findings into the validation report.
            if result.erc is not None:
                erc_findings = erc_to_findings(result.erc)
                report_path = analysis_dir / "validation_report.json"
                if report_path.is_file():
                    data = json.loads(report_path.read_text(encoding="utf-8"))
                    existing = data.get("findings", [])
                    existing.extend(asdict(f) for f in erc_findings)
                    data["findings"] = existing
                    data["erc"] = result.erc.to_dict()
                    report_path.write_text(
                        json.dumps(data, indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
            return analysis_dir

        _run_step(result, "analysis", _analysis, required=True)
        if result.status == FAILED:
            return result
    else:
        result.steps.append(FlowStep(name="analysis", status=SKIPPED))

    # 4-6. PCB steps need a board file.
    board = Path(pcb_path) if pcb_path is not None else None
    if board is not None and not board.is_file():
        board = None

    if board is None:
        for name in ("autolayout", "routing"):
            result.steps.append(FlowStep(
                name=name, status=SKIPPED,
                error="No .kicad_pcb file provided",
            ))
        return result

    # 4. Auto-layout.
    if run_autolayout:
        def _autolayout():
            from ..orchestration import AnalysisOptions, run_pipeline
            from ..pcb.autolayout import OptimizationConfig, run_auto_layout

            ctx = analysis_ctx
            if ctx is None:
                # Analysis was skipped: run it now so layout has its context.
                options = AnalysisOptions(
                    out_dir=out_dir,
                    kicad_cli=kicad_cli,
                    project_name=project_name,
                    pcb_path=board,
                    enable_understanding=True,
                    enable_review=True,
                    enable_layout=True,
                    enable_pcb_review=False,
                )
                _, ctx, _ = run_pipeline(schematic, options)
            config = OptimizationConfig(
                iterations=autolayout_iterations, seed=autolayout_seed
            )
            export_path = out_dir / "optimized_board.kicad_pcb"
            layout = run_auto_layout(
                ctx, pcb_path=board, config=config,
                kicad_cli=kicad_cli, export_path=export_path,
                run_feedback=False,
            )
            if layout.export and layout.export.ok:
                result.layout_pcb = str(export_path)
                return export_path
            raise RuntimeError(
                layout.reason or "Auto-layout did not produce a board."
            )

        _run_step(result, "autolayout", _autolayout)
    else:
        result.steps.append(FlowStep(name="autolayout", status=SKIPPED))

    # 5. Auto-routing on the placed board (or the source board).
    if run_routing:
        def _routing():
            from ..pcb.autorouting import run_routing as route
            from ..pcb.autorouting.report import write_routing_output

            source = Path(result.layout_pcb) if result.layout_pcb else board
            export_path = out_dir / "routed_board.kicad_pcb"
            routing = route(
                source,
                output_pcb=export_path,
                kicad_cli=kicad_cli,
                step_mm=routing_step_mm,
                max_nets=routing_max_nets,
                time_limit_s=routing_time_limit_s,
                validate=True,
            )
            # Write the M15 report set next to the routed board.
            write_routing_output(
                out_dir, routing,
                pcb_path=source, schematic_path=schematic,
            )
            if routing.export and routing.export.status == "COMPLETED":
                result.routed_pcb = str(export_path)
                return export_path
            raise RuntimeError(
                routing.reason or "Auto-routing did not produce a board."
            )

        _run_step(result, "routing", _routing)
    else:
        result.steps.append(FlowStep(name="routing", status=SKIPPED))

    # 7. Open the result in KiCad.
    if open_when_done:
        def _open():
            target = Path(result.routed_pcb or result.layout_pcb or board)
            tool = "pcbnew" if target.suffix == ".kicad_pcb" else "eeschema"
            open_in_kicad(target, tool)
            return target

        _run_step(result, "open", _open)

    return result
