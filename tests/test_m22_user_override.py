"""M22.1 tests: user override for functional block assignment.

Covers the override model, the file round trip, the priority rules (a user
lock is never replaced by the automatic classification), the conflict
detection and the CLI command.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from phase1.blocks.classifier import BlockAssignment  # noqa: E402
from phase1.blocks.override import (  # noqa: E402
    EXCLUDED_BLOCK,
    OP_ASSIGN,
    OP_EXCLUDE,
    OP_LOCK,
    OverrideError,
    OverrideSet,
    UserOverride,
    apply_overrides,
    build_override,
    load_overrides,
    save_overrides,
)


# --- model ----------------------------------------------------------------

def test_override_requires_reference():
    with pytest.raises(OverrideError, match="reference"):
        UserOverride(reference="", assigned_block="POWER")


def test_override_rejects_unknown_source():
    with pytest.raises(OverrideError, match="source"):
        UserOverride(reference="U1", assigned_block="POWER", source="magic")


def test_override_sets_timestamp():
    override = UserOverride(reference="U1", assigned_block="POWER")
    assert override.timestamp


def test_override_to_dict():
    override = UserOverride(
        reference="U1", assigned_block="POWER", locked=True, user_note="test"
    )
    data = override.to_dict()
    assert data["reference"] == "U1"
    assert data["locked"] is True
    assert data["user_note"] == "test"


# --- file round trip ------------------------------------------------------

def test_save_and_load_round_trip(tmp_path):
    overrides = OverrideSet()
    overrides.add(UserOverride(
        reference="U1", assigned_block="POWER", locked=True, user_note="keep"
    ))
    overrides.add(UserOverride(
        reference="U2", assigned_block="COMMUNICATION"
    ))
    path = tmp_path / "overrides.yaml"
    save_overrides(overrides, path)
    loaded = load_overrides(path)
    assert len(loaded.overrides) == 2
    assert loaded.get("U1").locked is True
    assert loaded.get("U1").user_note == "keep"
    assert loaded.get("U2").assigned_block == "COMMUNICATION"


def test_load_missing_file_gives_empty_set(tmp_path):
    overrides = load_overrides(tmp_path / "missing.yaml")
    assert overrides.overrides == {}


def test_load_none_gives_empty_set():
    assert load_overrides(None).overrides == {}


def test_load_rejects_bad_schema(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text("schema_version: 99\noverrides: []\n", encoding="utf-8")
    with pytest.raises(OverrideError, match="schema_version"):
        load_overrides(path)


def test_load_rejects_entry_without_reference(tmp_path):
    path = tmp_path / "bad.yaml"
    path.write_text(
        "schema_version: 1\noverrides:\n  - assigned_block: POWER\n",
        encoding="utf-8",
    )
    with pytest.raises(OverrideError, match="reference"):
        load_overrides(path)


# --- apply overrides ------------------------------------------------------

def _assignment(reference="U1", block="NEEDS_REVIEW"):
    return BlockAssignment(
        reference=reference, primary_block=block, status="SUGGESTED"
    )


def test_apply_assign_replaces_block():
    assignments = [_assignment("U1", "POWER_SUPPLY")]
    overrides = OverrideSet()
    overrides.add(UserOverride(reference="U1", assigned_block="PROTECTION"))
    result, conflicts = apply_overrides(assignments, overrides)
    assert result[0].primary_block == "PROTECTION"
    assert result[0].status == "USER_OVERRIDE"
    assert result[0].source == "user_override"
    assert not conflicts


def test_apply_keeps_original_block():
    assignments = [_assignment("U1", "POWER_SUPPLY")]
    overrides = OverrideSet()
    override = UserOverride(reference="U1", assigned_block="PROTECTION")
    overrides.add(override)
    apply_overrides(assignments, overrides)
    assert override.original_block == "POWER_SUPPLY"


def test_apply_lock_sets_status():
    assignments = [_assignment("U1", "POWER_SUPPLY")]
    overrides = OverrideSet()
    overrides.add(UserOverride(
        reference="U1", assigned_block="PROTECTION", locked=True
    ))
    result, _ = apply_overrides(assignments, overrides)
    assert result[0].primary_block == "PROTECTION"
    assert result[0].status == "USER_LOCKED"
    assert result[0].locked is True
    assert result[0].source == "user_lock"


def test_apply_lock_clears_secondary_blocks():
    assignment = BlockAssignment(
        reference="U1", primary_block="POWER",
        secondary_blocks=["CONTROL", "COMMUNICATION"],
    )
    overrides = OverrideSet()
    overrides.add(UserOverride(
        reference="U1", assigned_block="PROTECTION", locked=True
    ))
    result, _ = apply_overrides([assignment], overrides)
    assert result[0].secondary_blocks == []


def test_apply_missing_component_is_conflict():
    assignments = [_assignment("U1")]
    overrides = OverrideSet()
    overrides.add(UserOverride(reference="U9", assigned_block="POWER"))
    result, conflicts = apply_overrides(assignments, overrides)
    assert len(conflicts) == 1
    assert conflicts[0]["kind"] == "MISSING_COMPONENT"
    # The override is kept, not dropped.
    assert overrides.get("U9") is not None


def test_apply_unknown_block_is_conflict():
    assignments = [_assignment("U1")]
    overrides = OverrideSet()
    overrides.add(UserOverride(reference="U1", assigned_block="NOT_A_BLOCK"))
    result, conflicts = apply_overrides(
        assignments, overrides, known_blocks={"POWER", "CONTROL"}
    )
    assert any(c["kind"] == "UNKNOWN_BLOCK" for c in conflicts)
    # The override is still applied so the user sees the problem.
    assert result[0].primary_block == "NOT_A_BLOCK"


def test_apply_evidence_records_override():
    assignments = [_assignment("U1")]
    overrides = OverrideSet()
    overrides.add(UserOverride(
        reference="U1", assigned_block="POWER", user_note="confirmed"
    ))
    result, _ = apply_overrides(assignments, overrides)
    assert any("User override" in e for e in result[0].evidence)
    assert any("confirmed" in e for e in result[0].evidence)


def test_apply_empty_overrides_changes_nothing():
    assignments = [_assignment("U1", "POWER")]
    result, conflicts = apply_overrides(assignments, OverrideSet())
    assert result[0].primary_block == "POWER"
    assert result[0].source == "automatic"
    assert not conflicts


# --- build_override -------------------------------------------------------

def test_build_assign():
    override = build_override("U1", "POWER", OP_ASSIGN, "note")
    assert override.assigned_block == "POWER"
    assert override.locked is False
    assert override.user_note == "note"


def test_build_lock():
    override = build_override("U1", "POWER", OP_LOCK)
    assert override.locked is True
    assert override.source == "user_lock"


def test_build_exclude():
    override = build_override("U1", "", OP_EXCLUDE)
    assert override.assigned_block == EXCLUDED_BLOCK
    assert override.excluded is True


def test_build_rejects_unknown_operation():
    with pytest.raises(OverrideError, match="operation"):
        build_override("U1", "POWER", "teleport")


# --- CLI ------------------------------------------------------------------

def test_cli_override_assign(tmp_path):
    from phase1.cli import main

    path = tmp_path / "overrides.yaml"
    code = main([
        "override", "U1", "--block", "POWER",
        "--override-file", str(path), "--note", "test",
    ])
    assert code == 0
    loaded = load_overrides(path)
    assert loaded.get("U1").assigned_block == "POWER"


def test_cli_override_lock(tmp_path):
    from phase1.cli import main

    path = tmp_path / "overrides.yaml"
    code = main([
        "override", "U1", "--block", "POWER", "--lock",
        "--override-file", str(path),
    ])
    assert code == 0
    assert load_overrides(path).get("U1").locked is True


def test_cli_override_unlock(tmp_path):
    from phase1.cli import main

    path = tmp_path / "overrides.yaml"
    main(["override", "U1", "--block", "POWER", "--lock",
          "--override-file", str(path)])
    code = main(["override", "U1", "--unlock", "--override-file", str(path)])
    assert code == 0
    assert load_overrides(path).get("U1").locked is False


def test_cli_override_exclude(tmp_path):
    from phase1.cli import main

    path = tmp_path / "overrides.yaml"
    code = main([
        "override", "U1", "--exclude", "--override-file", str(path),
    ])
    assert code == 0
    assert load_overrides(path).get("U1").excluded is True


def test_cli_override_reset(tmp_path):
    from phase1.cli import main

    path = tmp_path / "overrides.yaml"
    main(["override", "U1", "--block", "POWER",
          "--override-file", str(path)])
    code = main(["override", "--reset", "U1", "--override-file", str(path)])
    assert code == 0
    assert load_overrides(path).get("U1") is None


def test_cli_override_reset_missing(tmp_path):
    from phase1.cli import main

    code = main([
        "override", "--reset", "U9",
        "--override-file", str(tmp_path / "overrides.yaml"),
    ])
    assert code == 1


def test_cli_override_list(tmp_path, capsys):
    import json

    from phase1.cli import main

    path = tmp_path / "overrides.yaml"
    main(["override", "U1", "--block", "POWER",
          "--override-file", str(path)])
    capsys.readouterr()  # drop the assign output
    code = main(["override", "--list", "--override-file", str(path)])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["override_count"] == 1


def test_cli_override_needs_an_operation(tmp_path):
    from phase1.cli import main

    code = main([
        "override", "U1", "--override-file", str(tmp_path / "o.yaml"),
    ])
    assert code == 1


# --- pipeline integration -------------------------------------------------

def test_pipeline_applies_overrides(tmp_path):
    """The blocks stage applies the override file to the assignments."""
    from phase1.blocks.classifier import classify_blocks
    from phase1.blocks.rules import load_block_config

    config = load_block_config(
        ROOT / "src" / "phase1" / "config" / "block_hierarchy.yaml"
    )
    # Two components, no topology roles: both stay NEEDS_REVIEW.
    from phase1.circuit.topology_analyzer import TopologyResult
    from phase1.models import Component

    components = [Component(reference="U1"), Component(reference="U2")]
    topology = TopologyResult()
    assignments = classify_blocks(components, topology, config)
    assert all(a.primary_block == "NEEDS_REVIEW" for a in assignments)

    overrides = OverrideSet()
    overrides.add(UserOverride(
        reference="U1", assigned_block="POWER", locked=True
    ))
    result, conflicts = apply_overrides(
        assignments, overrides, set(config.blocks)
    )
    by_ref = {a.reference: a for a in result}
    assert by_ref["U1"].primary_block == "POWER"
    assert by_ref["U1"].locked is True
    assert by_ref["U2"].primary_block == "NEEDS_REVIEW"
    assert not conflicts


def test_lock_survives_second_automatic_run():
    """A locked override is not replaced when the automatic run repeats."""
    assignments = [_assignment("U1", "POWER")]
    overrides = OverrideSet()
    overrides.add(UserOverride(
        reference="U1", assigned_block="PROTECTION", locked=True
    ))
    first, _ = apply_overrides(assignments, overrides)
    assert first[0].primary_block == "PROTECTION"

    # A second automatic run produces a fresh assignment.
    fresh = [_assignment("U1", "POWER")]
    second, _ = apply_overrides(fresh, overrides)
    assert second[0].primary_block == "PROTECTION"
    assert second[0].locked is True
