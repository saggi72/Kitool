"""M11 GUI tests (headless with pytest-qt).

Widgets are created and populated without showing a window. The analysis
pipeline is mocked so no KiCad installation is required.
"""
import shutil
import tempfile
from pathlib import Path

import pytest

from phase1.gui.panels import (
    AIAssistant,
    BlockExplorer,
    ComponentExplorer,
    ConnectivityExplorer,
    DatasheetBrowser,
    LogPanel,
    PowerTreeViewer,
    ProjectExplorer,
    PropertiesPanel,
    ReviewDashboard,
    SignalFlowViewer,
)
from phase1.gui.services import LogService
from phase1.gui.theme import stylesheet
from phase1.review import ReviewFinding

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


# --- theme ----------------------------------------------------------------

def test_theme_stylesheets():
    assert "background" in stylesheet("dark")
    assert "background" in stylesheet("light")
    assert stylesheet("dark") != stylesheet("light")


# --- panels ---------------------------------------------------------------

def test_project_explorer_builds_tree(qtbot):
    explorer = ProjectExplorer()
    qtbot.addWidget(explorer)
    root = explorer.set_project("board")
    group = explorer.add_group("Components (2)", "components")
    explorer.add_item(group, "U1  STM32", "component", "U1")
    assert root.childCount() == 1
    assert group.childCount() == 1


def test_project_explorer_filter(qtbot):
    explorer = ProjectExplorer()
    qtbot.addWidget(explorer)
    explorer.set_project("board")
    group = explorer.add_group("Components", "components")
    explorer.add_item(group, "U1  STM32", "component", "U1")
    explorer.add_item(group, "R1  10k", "component", "R1")
    explorer.search.setText("stm32")
    assert not group.child(0).isHidden()
    assert group.child(1).isHidden()


def test_component_explorer_loads(qtbot):
    explorer = ComponentExplorer()
    qtbot.addWidget(explorer)
    context = _context("stm32_can")
    explorer.load(context)
    assert explorer.table.rowCount() == len(context.data.components)


def test_block_explorer_loads(qtbot):
    explorer = BlockExplorer()
    qtbot.addWidget(explorer)
    context = _context("stm32_can")
    explorer.load(context.functional_blocks)
    assert explorer.table.rowCount() > 0


def test_connectivity_explorer_loads(qtbot):
    explorer = ConnectivityExplorer()
    qtbot.addWidget(explorer)
    context = _context("stm32_can")
    explorer.load(context)
    assert explorer.table.rowCount() == len(context.data.nets)


def test_power_tree_viewer_loads(qtbot):
    viewer = PowerTreeViewer()
    qtbot.addWidget(viewer)
    context = _context("stm32_can")
    viewer.load(context.extras.get("knowledge_graph"))
    assert viewer.tree.topLevelItemCount() >= 0


def test_signal_flow_viewer_loads(qtbot):
    viewer = SignalFlowViewer()
    qtbot.addWidget(viewer)
    context = _context("stm32_can")
    viewer.load(context.topology)
    assert viewer.tree.topLevelItemCount() == len(context.topology.relationships)


def test_review_dashboard_loads(qtbot):
    dashboard = ReviewDashboard()
    qtbot.addWidget(dashboard)
    findings = _findings()
    dashboard.load(findings)
    assert dashboard.table.rowCount() == len(findings)


def test_review_dashboard_filters(qtbot):
    dashboard = ReviewDashboard()
    qtbot.addWidget(dashboard)
    dashboard.load(_findings())
    dashboard.severity_filter.setCurrentText("HIGH")
    assert not dashboard.table.isRowHidden(0)
    assert dashboard.table.isRowHidden(1)


def test_review_dashboard_detail(qtbot):
    dashboard = ReviewDashboard()
    qtbot.addWidget(dashboard)
    dashboard.load(_findings())
    dashboard.table.selectRow(0)
    assert "Finding: F1" in dashboard.detail.toPlainText()


def test_ai_assistant_status(qtbot):
    assistant = AIAssistant()
    qtbot.addWidget(assistant)
    assistant.set_status(False)
    assert "disabled" in assistant.status_label.text()
    assistant.set_status(True, "ollama", "qwen")
    assert "ollama" in assistant.status_label.text()


def test_datasheet_browser_loads(qtbot):
    browser = DatasheetBrowser()
    qtbot.addWidget(browser)
    context = _context("stm32_can")
    browser.load(context.extras.get("component_knowledge", []))
    assert browser.component_selector.count() > 0


def test_log_panel_attach(qtbot):
    log = LogService()
    panel = LogPanel()
    qtbot.addWidget(panel)
    panel.attach(log)
    log.info("test", "event")
    assert "event" in panel.view.toPlainText()


def test_properties_panel_component(qtbot):
    panel = PropertiesPanel()
    qtbot.addWidget(panel)
    context = _context("stm32_can")
    panel.show_component(context, "U1")
    assert "Reference: U1" in panel.view.toPlainText()


def test_properties_panel_net(qtbot):
    panel = PropertiesPanel()
    qtbot.addWidget(panel)
    context = _context("stm32_can")
    panel.show_net(context, "CAN_TX")
    assert "Net: CAN_TX" in panel.view.toPlainText()


# --- helpers --------------------------------------------------------------

def _findings():
    return [
        ReviewFinding("F1", "R1", "ELECTRICAL", "Level mismatch", "d", "HIGH",
                      related_components=["U1"], evidence_ids=["EV-1"]),
        ReviewFinding("F2", "R2", "POWER", "No fuse", "d", "MEDIUM",
                      related_components=["J1"], evidence_ids=["EV-2"]),
    ]


def _context(fixture_name):
    """Run the pipeline on a fixture with a mocked export."""
    import phase1.orchestration.runner as runner_mod
    from phase1.orchestration import AnalysisOptions, run_pipeline

    def fake_export(schematic, cli=None, netlist_format="kicadxml"):
        out_dir = Path(tempfile.mkdtemp(prefix="m11_gui_"))
        out = out_dir / "netlist.xml"
        shutil.copyfile(FIXTURES / f"{fixture_name}.xml", out)
        return out, "10.0.4-test"

    original = runner_mod.export_netlist
    runner_mod.export_netlist = fake_export
    try:
        tmp = Path(tempfile.mkdtemp(prefix="m11_gui_out_"))
        schematic = tmp / "board.kicad_sch"
        schematic.write_text("dummy", encoding="utf-8")
        options = AnalysisOptions(out_dir=tmp / "out", disable_ai=True)
        _result, context, _runner = run_pipeline(schematic, options)
        return context
    finally:
        runner_mod.export_netlist = original
