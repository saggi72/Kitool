"""M11 service layer tests (headless, no Qt widgets)."""
import json
from pathlib import Path

import pytest

from phase1.gui.services import (
    AnalysisRequest,
    AnalysisService,
    AppSettings,
    KnowledgeService,
    LogService,
    ReportService,
    ReviewService,
    SettingsService,
)
from phase1.gui.services.settings import SettingsError, validate_settings
from phase1.review import ReviewFinding

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


# --- logging --------------------------------------------------------------

def test_log_service_records_entries():
    log = LogService()
    log.info("analysis", "start", project_id="board")
    log.error("analysis", "failed", error="boom")
    assert len(log.entries()) == 2
    assert len(log.entries("ERROR")) == 1


def test_log_service_never_logs_secrets():
    log = LogService()
    entry = log.info("ai", "request", api_key="secret-value", model="m")
    assert "secret-value" not in entry.format()
    assert "model" in entry.format()


def test_log_service_notifies_subscribers():
    log = LogService()
    seen = []
    log.subscribe(seen.append)
    log.warning("test", "event")
    assert len(seen) == 1
    assert seen[0].severity == "WARNING"


def test_log_service_writes_file(tmp_path):
    path = tmp_path / "app.log"
    log = LogService(log_file=path)
    log.info("test", "event", detail="x")
    assert path.is_file()
    assert "event" in path.read_text(encoding="utf-8")


# --- settings -------------------------------------------------------------

def test_settings_defaults():
    settings = AppSettings()
    assert settings.theme == "dark"
    assert settings.ai_enabled is False


def test_settings_validation_rejects_bad_theme():
    settings = AppSettings(theme="neon")
    problems = validate_settings(settings)
    assert any("theme" in p for p in problems)


def test_settings_validation_rejects_bad_provider():
    settings = AppSettings(ai_provider="cloud")
    assert any("provider" in p for p in validate_settings(settings))


def test_settings_validation_requires_model_when_enabled():
    settings = AppSettings(ai_enabled=True, ai_provider="ollama", ai_model="")
    assert any("model" in p for p in validate_settings(settings))


def test_settings_save_and_load(tmp_path):
    path = tmp_path / "settings.json"
    service = SettingsService(path)
    service.settings = AppSettings(theme="light", ai_model="qwen")
    service.save()
    loaded = SettingsService(path).load()
    assert loaded.theme == "light"
    assert loaded.ai_model == "qwen"


def test_settings_never_persist_api_key(tmp_path):
    path = tmp_path / "settings.json"
    service = SettingsService(path)
    service.settings = AppSettings(ai_api_key="secret")
    service.save()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "ai_api_key" not in data


def test_settings_save_rejects_invalid(tmp_path):
    service = SettingsService(tmp_path / "settings.json")
    service.settings = AppSettings(theme="neon")
    with pytest.raises(SettingsError, match="theme"):
        service.save()


def test_settings_reset():
    service = SettingsService()
    service.settings = AppSettings(theme="light")
    assert service.reset().theme == "dark"


# --- review ---------------------------------------------------------------

def _findings():
    return [
        ReviewFinding("F1", "R1", "ELECTRICAL", "t", "d", "HIGH",
                      evidence_ids=["EV-1"]),
        ReviewFinding("F2", "R2", "POWER", "t", "d", "MEDIUM",
                      evidence_ids=["EV-2"]),
    ]


def test_review_service_loads_findings():
    service = ReviewService()
    service.load_findings(_findings())
    assert len(service.findings) == 2
    assert service.severity_counts() == {"HIGH": 1, "MEDIUM": 1}


def test_review_service_filters():
    service = ReviewService()
    service.load_findings(_findings())
    assert len(service.findings_by_severity("HIGH")) == 1
    assert len(service.findings_by_category("POWER")) == 1


def test_review_service_decide():
    service = ReviewService()
    service.load_findings(_findings())
    record = service.decide("F1", "CONFIRM", comment="ok")
    assert record.new_status == "CONFIRMED"
    assert len(service.findings_by_status("CONFIRMED")) == 1


def test_review_service_save_and_load(tmp_path):
    service = ReviewService()
    service.load_findings(_findings())
    service.decide("F1", "CONFIRM", comment="ok")
    path = tmp_path / "decisions.json"
    service.save(path)

    other = ReviewService()
    other.load_findings(_findings())
    other.load(path)
    assert len(other.history()) == 1


# --- knowledge ------------------------------------------------------------

def test_knowledge_service_loads_database(tmp_path):
    path = tmp_path / "db.yaml"
    path.write_text("""schema_version: 1
components:
  - part_number: MCP2551
    manufacturer: Microchip
""", encoding="utf-8")
    service = KnowledgeService()
    database = service.load_database(path)
    assert len(database.entries) == 1
    assert service.lookup_component("MCP2551")["manufacturer"] == "Microchip"


def test_knowledge_service_search():
    service = KnowledgeService()
    service.load_database(None)
    assert service.search_components("anything") == []


def test_knowledge_service_loads_rules():
    service = KnowledgeService()
    rules = service.load_rules(ROOT / "src" / "phase1" / "config" / "knowledge_rules.yaml")
    assert len(rules) >= 10


# --- report ---------------------------------------------------------------

def test_report_service_lists_reports(tmp_path):
    (tmp_path / "a.html").write_text("x", encoding="utf-8")
    (tmp_path / "b.json").write_text("{}", encoding="utf-8")
    service = ReportService()
    reports = service.list_reports(tmp_path)
    assert len(reports) == 2


def test_report_service_open_missing(tmp_path):
    service = ReportService()
    assert service.open_report(tmp_path / "missing.html") is False


# --- analysis (mocked export) --------------------------------------------

def test_analysis_service_runs_pipeline(tmp_path, monkeypatch):
    import phase1.orchestration.runner as runner_mod

    def fake_export(schematic, cli=None, netlist_format="kicadxml"):
        import shutil
        import tempfile

        out_dir = Path(tempfile.mkdtemp(prefix="m11_test_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / "stm32_can.xml", out)
        return out, "10.0.4-test"

    monkeypatch.setattr(runner_mod, "export_netlist", fake_export)
    schematic = tmp_path / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")

    service = AnalysisService()
    request = AnalysisRequest(
        schematic=schematic,
        output_dir=tmp_path / "out",
        disable_ai=True,
    )
    outcome = service.run(request, write_outputs=False)
    assert outcome.pipeline_status == "COMPLETED"
    assert outcome.findings
    assert len(service.log.entries()) == 2


def test_analysis_service_build_options():
    service = AnalysisService()
    request = AnalysisRequest(
        schematic=Path("board.kicad_sch"),
        output_dir=Path("out"),
        disable_ai=True,
    )
    options = service.build_options(request)
    assert options.disable_ai is True
    assert options.enable_review is True
