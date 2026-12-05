"""Pipeline stage framework (M08.2).

Each stage records its own status, timing, error and output key. A stage
failure is isolated: independent stages still run and the pipeline reports
COMPLETED_WITH_WARNINGS instead of aborting.
"""
from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

PENDING = "PENDING"
RUNNING = "RUNNING"
COMPLETED = "COMPLETED"
COMPLETED_WITH_WARNINGS = "COMPLETED_WITH_WARNINGS"
FAILED = "FAILED"
SKIPPED = "SKIPPED"

# Stages that must succeed for the pipeline to produce a usable result.
REQUIRED_STAGES = {"parse"}


@dataclass
class StageResult:
    name: str
    status: str = PENDING
    started_at: str = ""
    finished_at: str = ""
    duration_ms: float = 0.0
    error: str = ""
    output_key: str = ""
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_ms": round(self.duration_ms, 2),
            "error": self.error,
            "output_key": self.output_key,
            "notes": list(self.notes),
        }


@dataclass
class PipelineContext:
    """Shared state passed between stages."""

    schematic: Any = None
    options: Any = None
    config_dir: Any = None
    kicad_version: str = ""
    data: Any = None
    pin_logic: Any = None
    pin_logic_result: Any = None
    topology: Any = None
    block_assignments: Any = None
    functional_blocks: Any = None
    ai_result: Any = None
    validation: Any = None
    summary: Any = None
    graph: Any = None
    graph_analysis: Any = None
    rule_config: Any = None
    block_rules: Any = None
    block_config: Any = None
    ai_config: Any = None
    waivers: Any = None
    unified_model: Any = None
    consistency: Any = None
    conflicts: Any = None
    extras: dict[str, Any] = field(default_factory=dict)


class PipelineRunner:
    """Runs named stages in order with per-stage status tracking."""

    def __init__(self) -> None:
        self.stages: list[StageResult] = []
        self._results: dict[str, StageResult] = {}

    def run(
        self,
        name: str,
        func: Callable[[PipelineContext], Any],
        ctx: PipelineContext,
        output_key: str = "",
        required: bool | None = None,
    ) -> Any:
        """Run one stage. Returns the stage output or None on failure."""
        result = StageResult(name=name, output_key=output_key or name)
        self.stages.append(result)
        self._results[name] = result

        is_required = (name in REQUIRED_STAGES) if required is None else required
        result.status = RUNNING
        result.started_at = datetime.now(timezone.utc).isoformat()
        started = time.perf_counter()
        try:
            output = func(ctx)
        except Exception as exc:  # stage isolation: never abort the pipeline
            result.duration_ms = (time.perf_counter() - started) * 1000
            result.finished_at = datetime.now(timezone.utc).isoformat()
            result.status = FAILED
            result.error = f"{type(exc).__name__}: {exc}"
            result.notes.append(traceback.format_exc(limit=3))
            if is_required:
                raise
            return None

        result.duration_ms = (time.perf_counter() - started) * 1000
        result.finished_at = datetime.now(timezone.utc).isoformat()
        result.status = COMPLETED
        if output_key:
            setattr(ctx, output_key, output)
        return output

    def skip(self, name: str, reason: str) -> None:
        result = StageResult(name=name, status=SKIPPED, notes=[reason])
        self.stages.append(result)
        self._results[name] = result

    def mark_warnings(self, name: str, notes: list[str]) -> None:
        result = self._results.get(name)
        if result is None:
            return
        result.status = COMPLETED_WITH_WARNINGS
        result.notes.extend(notes)

    @property
    def failed_stages(self) -> list[str]:
        return [s.name for s in self.stages if s.status == FAILED]

    @property
    def status(self) -> str:
        if any(s.status == FAILED for s in self.stages if s.name in REQUIRED_STAGES):
            return FAILED
        if self.failed_stages:
            return COMPLETED_WITH_WARNINGS
        if any(s.status == COMPLETED_WITH_WARNINGS for s in self.stages):
            return COMPLETED_WITH_WARNINGS
        return COMPLETED

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "status": self.status,
            "stage_count": len(self.stages),
            "failed_stages": self.failed_stages,
            "stages": [s.to_dict() for s in self.stages],
        }
