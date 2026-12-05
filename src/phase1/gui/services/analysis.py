"""Analysis service (M11.1).

Runs the M01-M10 pipeline for the GUI. The heavy work happens in the pipeline;
this service only prepares options, runs the pipeline and exposes the result.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ...orchestration import AnalysisOptions, AnalysisResult, run_pipeline
from ...reporting.output import write_structured_output
from .log import LogService


@dataclass
class AnalysisRequest:
    schematic: Path
    output_dir: Path
    pin_logic_path: Path | None = None
    kicad_cli: str | None = None
    config_dir: Path | None = None
    ai_config_path: Path | None = None
    disable_ai: bool = False
    waiver_path: Path | None = None
    project_name: str = ""
    component_db_path: Path | None = None
    user_db_path: Path | None = None
    knowledge_rules_path: Path | None = None
    enable_understanding: bool = True
    enable_review: bool = True
    pcb_path: Path | None = None


@dataclass
class AnalysisOutcome:
    result: AnalysisResult
    context: object
    runner: object
    output_dir: Path
    review_result: object = None
    understanding: dict = field(default_factory=dict)

    @property
    def pipeline_status(self) -> str:
        return self.runner.status

    @property
    def findings(self) -> list:
        if self.review_result is None:
            return []
        return self.review_result.findings


class AnalysisService:
    """Prepares and runs the analysis pipeline for the GUI."""

    def __init__(self, log: LogService | None = None) -> None:
        self.log = log or LogService()

    def build_options(self, request: AnalysisRequest) -> AnalysisOptions:
        return AnalysisOptions(
            out_dir=request.output_dir,
            pin_logic_path=request.pin_logic_path,
            kicad_cli=request.kicad_cli,
            config_dir=request.config_dir,
            ai_config_path=request.ai_config_path,
            disable_ai=request.disable_ai,
            waiver_path=request.waiver_path,
            project_name=request.project_name,
            component_db_path=request.component_db_path,
            user_db_path=request.user_db_path,
            knowledge_rules_path=request.knowledge_rules_path,
            enable_understanding=request.enable_understanding,
            enable_review=request.enable_review,
            pcb_path=request.pcb_path,
        )

    def run(self, request: AnalysisRequest, write_outputs: bool = True) -> AnalysisOutcome:
        """Run the pipeline and optionally write the structured output."""
        self.log.info(
            "analysis", "start",
            project_id=request.project_name or request.schematic.stem,
            schematic=str(request.schematic),
        )
        options = self.build_options(request)
        result, context, runner = run_pipeline(request.schematic, options)

        output_dir = Path(result.out_dir)
        if write_outputs:
            output_dir = write_structured_output(
                context, result, runner, request.output_dir
            )

        self.log.info(
            "analysis", "finish",
            project_id=request.project_name or request.schematic.stem,
            pipeline_status=runner.status,
            findings=len(context.extras.get("review_result").findings)
            if context.extras.get("review_result") else 0,
        )
        return AnalysisOutcome(
            result=result,
            context=context,
            runner=runner,
            output_dir=output_dir,
            review_result=context.extras.get("review_result"),
            understanding=context.extras.get("knowledge_graph", {}),
        )
