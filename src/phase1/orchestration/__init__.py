"""Pipeline orchestration package (M08.2)."""
from .runner import (
    AnalysisOptions,
    AnalysisResult,
    ai_analysis_output,
    run_pipeline,
)
from .stages import (
    COMPLETED,
    COMPLETED_WITH_WARNINGS,
    FAILED,
    PENDING,
    REQUIRED_STAGES,
    RUNNING,
    SKIPPED,
    PipelineContext,
    PipelineRunner,
    StageResult,
)

__all__ = [
    "AnalysisOptions",
    "AnalysisResult",
    "COMPLETED",
    "COMPLETED_WITH_WARNINGS",
    "FAILED",
    "PENDING",
    "PipelineContext",
    "PipelineRunner",
    "REQUIRED_STAGES",
    "RUNNING",
    "SKIPPED",
    "StageResult",
    "ai_analysis_output",
    "run_pipeline",
]
