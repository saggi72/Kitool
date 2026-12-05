"""M08 CLI tests: analyze, validate, export, inspect, config, doctor."""
import json
import shutil
import tempfile
from pathlib import Path

import pytest

import phase1.orchestration.runner as runner_mod
import phase1.pipeline as pipeline_mod
from phase1.cli import main

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


@pytest.fixture
def fake_export(monkeypatch):
    def _install(fixture_name):
        def fake(schematic, cli=None, netlist_format="kicadxml"):
            out_dir = Path(tempfile.mkdtemp(prefix="m08_cli_"))
            out = out_dir / "netlist.xml"
            shutil.copyfile(FIXTURES / f"{fixture_name}.xml", out)
            return out, "10.0.4-test"
        # analyze uses the runner; validate/export use the pipeline wrapper.
        monkeypatch.setattr(runner_mod, "export_netlist", fake)
        monkeypatch.setattr(pipeline_mod, "export_netlist", fake)
    return _install


def _schematic(tmp_path):
    path = tmp_path / "board.kicad_sch"
    path.write_text("dummy", encoding="utf-8")
    return path


def test_cli_analyze_writes_structured_output(tmp_path, fake_export, capsys):
    fake_export("stm32_can")
    out = tmp_path / "analysis_output"
    code = main(["analyze", str(_schematic(tmp_path)), "--output", str(out)])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["pipeline_status"] == "COMPLETED"
    analysis_dir = Path(payload["output_dir"])
    assert analysis_dir.is_dir()
    for name in ("circuit_model.json", "components.json", "connectivity_graph.json",
                 "functional_blocks.json", "power_tree.json", "signal_paths.json",
                 "validation_report.json", "ai_analysis.json", "conflicts.json",
                 "pipeline_log.json", "manifest.json", "analysis_report.html"):
        assert (analysis_dir / name).is_file(), name


def test_cli_validate(tmp_path, fake_export, capsys):
    fake_export("stm32_can")
    code = main(["validate", str(_schematic(tmp_path)),
                 "--output", str(tmp_path / "out")])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] in {"PASS", "WARNING", "NEEDS_REVIEW", "FAIL"}
    assert "counts" in payload


def test_cli_export_list(tmp_path, fake_export, capsys):
    fake_export("stm32_can")
    out = tmp_path / "out"
    code = main(["export", str(_schematic(tmp_path)), "--output", str(out),
                 "--format", "list"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert "circuit_model.json" in payload["files"]


def test_cli_export_single_file(tmp_path, fake_export, capsys):
    fake_export("stm32_can")
    out = tmp_path / "out"
    code = main(["export", str(_schematic(tmp_path)), "--output", str(out),
                 "--format", "manifest.json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == 1


def test_cli_export_missing_file(tmp_path, fake_export, capsys):
    fake_export("stm32_can")
    code = main(["export", str(_schematic(tmp_path)),
                 "--output", str(tmp_path / "out"), "--format", "nope.json"])
    assert code == 1


def test_cli_inspect(tmp_path, fake_export, capsys):
    fake_export("stm32_can")
    code = main(["inspect", str(_schematic(tmp_path))])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["component_count"] == 6
    assert payload["pin_status_counts"]["CONNECTED"] > 0


def test_cli_config(capsys):
    code = main(["config"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["files"]["block_rules.yaml"]["rules"] > 0
    assert not payload["errors"]


def test_cli_doctor(capsys):
    code = main(["doctor"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["checks"]["python"]["status"] == "OK"
    assert payload["checks"]["pyyaml"]["status"] == "OK"
    assert payload["checks"]["engine"]["version"]
    # kicad_cli may be missing on CI; the check must still be reported.
    assert "kicad_cli" in payload["checks"]


def test_cli_analyze_with_waivers(tmp_path, fake_export, capsys):
    fake_export("edge_cases")
    waivers = tmp_path / "waivers.yaml"
    waivers.write_text(
        "schema_version: 1\n"
        "waivers:\n"
        "  - rule_id: INP-002\n"
        "    reason: accepted\n"
        "    approved_by: lead\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    code = main(["analyze", str(_schematic(tmp_path)), "--output", str(out),
                 "--waivers", str(waivers)])
    # edge_cases contains a duplicate reference (INP-001, ERROR) -> exit code 2.
    assert code == 2
    payload = json.loads(capsys.readouterr().out)
    report = json.loads(
        (Path(payload["output_dir"]) / "validation_report.json").read_text(encoding="utf-8")
    )
    assert report["counts"].get("waived", 0) >= 1
