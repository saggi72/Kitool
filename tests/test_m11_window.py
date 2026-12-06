"""M11 main window and worker tests (headless)."""
import shutil
import tempfile
from pathlib import Path

import pytest

from phase1.gui.main_window import MainWindow
from phase1.gui.services import AppSettings
from phase1.gui.workers import Worker, WorkerThread

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


# --- worker ---------------------------------------------------------------

def test_worker_emits_result(qtbot):
    worker = Worker(lambda x: x * 2, 21)
    with qtbot.waitSignal(worker.finished, timeout=2000) as blocker:
        worker.run()
    assert blocker.args == [42]


def test_worker_emits_error(qtbot):
    def boom():
        raise RuntimeError("exploded")

    worker = Worker(boom)
    with qtbot.waitSignal(worker.failed, timeout=2000) as blocker:
        worker.run()
    assert "exploded" in blocker.args[0]


def test_worker_cancel_suppresses_result(qtbot):
    worker = Worker(lambda: "done")
    worker.cancel()
    results = []
    worker.finished.connect(results.append)
    worker.run()
    assert results == []


def test_worker_thread_runs(qtbot):
    worker = Worker(lambda: "thread-result")
    thread = WorkerThread(worker)
    with qtbot.waitSignal(worker.finished, timeout=3000) as blocker:
        thread.start()
    thread.wait(3000)
    assert blocker.args == ["thread-result"]


# --- main window ----------------------------------------------------------

@pytest.fixture
def window(qtbot):
    win = MainWindow(AppSettings(theme="dark", ai_enabled=False))
    qtbot.addWidget(win)
    return win


def test_main_window_builds(window):
    assert window.tabs.count() == 13
    assert window.project_dock is not None
    assert window.properties_dock is not None
    assert window.log_dock is not None


def test_main_window_tabs(window):
    titles = [window.tabs.tabText(i) for i in range(window.tabs.count())]
    assert "Components" in titles
    assert "Review" in titles
    assert "AI Assistant" in titles
    assert "Datasheets" in titles
    assert "Schematic" in titles
    assert "Auto-Layout" in titles
    assert "Routing" in titles


def test_main_window_theme_toggle(window):
    before = window.settings.theme
    window.toggle_theme()
    assert window.settings.theme != before


def test_main_window_status_bar(window):
    assert window.status_project.text() == "No project"
    assert "Pipeline" in window.status_pipeline.text()


def test_main_window_analysis_populates_panels(window, monkeypatch):
    import phase1.orchestration.runner as runner_mod

    def fake_export(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="m11_win_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / "stm32_can.xml", out)
        return out, "10.0.4-test"

    monkeypatch.setattr(runner_mod, "export_netlist", fake_export)
    tmp = Path(tempfile.mkdtemp(prefix="m11_win_out_"))
    schematic = tmp / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")
    window._schematic = schematic
    window.settings.default_output_dir = str(tmp / "out")

    from phase1.gui.services import AnalysisRequest

    request = AnalysisRequest(
        schematic=schematic,
        output_dir=tmp / "out",
        disable_ai=True,
        project_name="board",
    )
    outcome = window.analysis_service.run(request, write_outputs=False)
    window._on_analysis_done(outcome)

    assert window.component_explorer.table.rowCount() > 0
    assert window.review_dashboard.table.rowCount() > 0
    assert "Findings" in window.status_findings.text()


def test_main_window_review_decision(window, monkeypatch):
    import phase1.orchestration.runner as runner_mod

    def fake_export(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="m11_dec_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / "mixed_signal.xml", out)
        return out, "10.0.4-test"

    monkeypatch.setattr(runner_mod, "export_netlist", fake_export)
    tmp = Path(tempfile.mkdtemp(prefix="m11_dec_out_"))
    schematic = tmp / "board.kicad_sch"
    schematic.write_text("dummy", encoding="utf-8")

    from phase1.gui.services import AnalysisRequest

    request = AnalysisRequest(
        schematic=schematic, output_dir=tmp / "out", disable_ai=True,
    )
    outcome = window.analysis_service.run(request, write_outputs=False)
    window._on_analysis_done(outcome)

    finding_id = outcome.findings[0].finding_id
    window.review_dashboard.comment.setText("checked")
    window._on_decision(finding_id, "CONFIRM")
    assert window.review_service.workflow.status_of(finding_id) == "CONFIRMED"


def test_main_window_close_cleans_up(window):
    window.close()
    assert window.schematic_viewer._temp_dir is None
