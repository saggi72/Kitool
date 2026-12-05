"""M08 pipeline framework tests: stage tracking, isolation, resume."""
import json
from pathlib import Path

import pytest

from phase1.orchestration import (
    COMPLETED,
    COMPLETED_WITH_WARNINGS,
    FAILED,
    SKIPPED,
    PipelineContext,
    PipelineRunner,
)

ROOT = Path(__file__).resolve().parents[1]


def test_stage_records_status_and_timing():
    runner = PipelineRunner()
    ctx = PipelineContext()
    runner.run("ok", lambda c: 42, ctx, output_key="summary")
    stage = runner.stages[0]
    assert stage.status == COMPLETED
    assert stage.duration_ms >= 0
    assert stage.started_at and stage.finished_at
    assert ctx.summary == 42


def test_optional_stage_failure_is_isolated():
    runner = PipelineRunner()
    ctx = PipelineContext()

    def boom(c):
        raise RuntimeError("stage exploded")

    assert runner.run("optional", boom, ctx) is None
    assert runner.stages[0].status == FAILED
    assert "stage exploded" in runner.stages[0].error
    assert runner.status == COMPLETED_WITH_WARNINGS

    # Later independent stages still run.
    runner.run("after", lambda c: "ok", ctx)
    assert runner.stages[1].status == COMPLETED


def test_required_stage_failure_aborts():
    runner = PipelineRunner()
    ctx = PipelineContext()

    def boom(c):
        raise RuntimeError("parse failed")

    with pytest.raises(RuntimeError):
        runner.run("parse", boom, ctx, required=True)
    assert runner.status == FAILED


def test_skip_and_warnings():
    runner = PipelineRunner()
    runner.skip("ai", "disabled by user")
    assert runner.stages[0].status == SKIPPED
    assert runner.status == COMPLETED

    runner.run("graph", lambda c: None, PipelineContext())
    runner.mark_warnings("graph", ["partial data"])
    assert runner.stages[1].status == COMPLETED_WITH_WARNINGS
    assert runner.status == COMPLETED_WITH_WARNINGS


def test_pipeline_log_is_json_serializable():
    runner = PipelineRunner()
    runner.run("a", lambda c: 1, PipelineContext())
    runner.skip("b", "not needed")
    data = runner.to_dict()
    json.dumps(data)
    assert data["stage_count"] == 2
    assert data["status"] == COMPLETED


def test_stage_output_key_assignment():
    runner = PipelineRunner()
    ctx = PipelineContext()
    runner.run("topology", lambda c: {"insights": []}, ctx, output_key="topology")
    assert ctx.topology == {"insights": []}
