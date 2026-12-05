import shutil
from pathlib import Path

import phase1.pipeline as pipeline_mod
from phase1.pipeline import analyze

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _fake_export_factory(fixture_name: str):
    def fake_export(schematic, cli=None, netlist_format="kicadxml"):
        temp_dir = Path(fixture_name).parent
        # Copy into a fresh temp dir because the pipeline removes the parent.
        import tempfile
        out_dir = Path(tempfile.mkdtemp(prefix="phase1_test_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(fixture_name, out)
        return out, "10.0.4-test"
    return fake_export


def test_pipeline_end_to_end_with_mocked_export(tmp_path, monkeypatch):
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(
        pipeline_mod, "export_netlist",
        _fake_export_factory(str(FIXTURES / "stm32_can.xml")),
    )

    out_dir = tmp_path / "out"
    result = analyze(schematic, out_dir)

    for name in ("circuit_model.json", "connectivity_graph.json",
                 "functional_blocks.yaml", "validation_report.json",
                 "analysis_report.html", "manifest.json"):
        assert (out_dir / name).is_file(), name

    assert result["summary"]["component_count"] == 6
    assert result["validation"]["status"] in ("PASS", "WARNING", "ERROR")
    model = (out_dir / "circuit_model.json").read_text(encoding="utf-8")
    assert "libparts" in model
    assert "pin_status_counts" in model
