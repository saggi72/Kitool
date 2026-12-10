"""Main window (M11.2).

Layout: menu bar, toolbar, project explorer dock, central tab workspace,
properties dock, log dock and status bar. Heavy work runs through the
AnalysisService on a background worker.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QTabWidget,
    QToolBar,
)

from .dialogs import SettingsDialog
from .panels import (
    AIAssistant,
    AutoLayoutWorkspace,
    BlockExplorer,
    ComponentExplorer,
    ConnectivityExplorer,
    DatasheetBrowser,
    LogPanel,
    PCBReviewDashboard,
    PlacementFeedbackPanel,
    PCBWorkspace,
    PowerTreeViewer,
    ProjectExplorer,
    PropertiesPanel,
    ReviewDashboard,
    RoutingWorkspace,
    SchematicViewer,
    SignalFlowViewer,
    VisionInspector,
)
from .services import (
    AnalysisRequest,
    AnalysisService,
    AppSettings,
    KnowledgeService,
    LogService,
    ReportService,
    ReviewService,
    SettingsService,
)
from .theme import stylesheet
from .workers import Worker, WorkerThread


class MainWindow(QMainWindow):
    """Engineering workspace main window."""

    analysis_finished = pyqtSignal(object)

    def __init__(self, settings: AppSettings | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Phase 1 — Circuit Intelligence Workspace")
        self.resize(1500, 950)

        self.settings_service = SettingsService()
        self.settings = settings or self.settings_service.settings
        self.log = LogService()
        self.analysis_service = AnalysisService(self.log)
        self.review_service = ReviewService(self.log)
        self.knowledge_service = KnowledgeService(self.log)
        self.report_service = ReportService(self.log)

        self._outcome = None
        self._worker_thread: WorkerThread | None = None
        self._schematic: Path | None = None
        self._pcb: Path | None = None
        self._recent: list[str] = []

        self.setStyleSheet(stylesheet(self.settings.theme))
        self._build_central()
        self._build_docks()
        self._build_menu()
        self._build_toolbar()
        self._build_status_bar()
        self._connect_signals()

        self._auto_detect_kicad()
        self.log.info("app", "startup")

    # --- construction -----------------------------------------------------

    def _build_central(self) -> None:
        self.tabs = QTabWidget()

        self.component_explorer = ComponentExplorer()
        self.block_explorer = BlockExplorer()
        self.connectivity_explorer = ConnectivityExplorer()
        self.power_tree = PowerTreeViewer()
        self.signal_flow = SignalFlowViewer()
        self.review_dashboard = ReviewDashboard()
        self.ai_assistant = AIAssistant()
        self.datasheet_browser = DatasheetBrowser()
        self.schematic_viewer = SchematicViewer()
        self.pcb_workspace = PCBWorkspace()
        self.pcb_review_dashboard = PCBReviewDashboard()
        self.autolayout_workspace = AutoLayoutWorkspace()
        self.routing_workspace = RoutingWorkspace()
        self.vision_inspector = VisionInspector()
        self.placement_feedback = PlacementFeedbackPanel()

        self.tabs.addTab(self.component_explorer, "Components")
        self.tabs.addTab(self.block_explorer, "Functional Blocks")
        self.tabs.addTab(self.connectivity_explorer, "Connectivity")
        self.tabs.addTab(self.power_tree, "Power Tree")
        self.tabs.addTab(self.signal_flow, "Signal Flow")
        self.tabs.addTab(self.review_dashboard, "Review")
        self.tabs.addTab(self.ai_assistant, "AI Assistant")
        self.tabs.addTab(self.datasheet_browser, "Datasheets")
        self.tabs.addTab(self.schematic_viewer, "Schematic")
        self.tabs.addTab(self.pcb_workspace, "PCB")
        self.tabs.addTab(self.pcb_review_dashboard, "PCB Review")
        self.tabs.addTab(self.autolayout_workspace, "Auto-Layout")
        self.tabs.addTab(self.routing_workspace, "Routing")
        self.tabs.addTab(self.vision_inspector, "Vision Inspector")
        self.tabs.addTab(self.placement_feedback, "Placement Feedback")
        self.setCentralWidget(self.tabs)

    def _build_docks(self) -> None:
        self.project_explorer = ProjectExplorer()
        self.project_dock = QDockWidget("Project Explorer", self)
        self.project_dock.setWidget(self.project_explorer)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.project_dock)

        self.properties = PropertiesPanel()
        self.properties_dock = QDockWidget("Properties", self)
        self.properties_dock.setWidget(self.properties)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.properties_dock)

        self.log_panel = LogPanel()
        self.log_panel.attach(self.log)
        self.log_dock = QDockWidget("Output / Log", self)
        self.log_dock.setWidget(self.log_panel)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.log_dock)

    def _build_menu(self) -> None:
        menu = self.menuBar()

        file_menu = menu.addMenu("&File")
        self.action_open = QAction("Open Schematic...", self)
        self.action_open.triggered.connect(self.open_schematic)
        file_menu.addAction(self.action_open)
        self.action_open_pcb = QAction("Open PCB...", self)
        self.action_open_pcb.triggered.connect(self.open_pcb)
        file_menu.addAction(self.action_open_pcb)
        self.recent_menu = file_menu.addMenu("Recent Projects")
        self._refresh_recent_menu()
        file_menu.addSeparator()
        self.action_open_output = QAction("Open Output Folder", self)
        self.action_open_output.triggered.connect(self.open_output_folder)
        file_menu.addAction(self.action_open_output)
        self.action_export = QAction("Export Report...", self)
        self.action_export.triggered.connect(self.export_report)
        file_menu.addAction(self.action_export)
        file_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        circuit_menu = menu.addMenu("&Circuit")
        for label, index in (
            ("Components", 0), ("Functional Blocks", 1), ("Connectivity", 2),
            ("Power Tree", 3), ("Signal Flow", 4),
        ):
            action = QAction(label, self)
            action.triggered.connect(
                lambda _checked=False, i=index: self.tabs.setCurrentIndex(i)
            )
            circuit_menu.addAction(action)

        engineering_menu = menu.addMenu("&Engineering")
        for label, index in (
            ("Review Dashboard", 5), ("Datasheets", 7), ("Schematic", 8),
        ):
            action = QAction(label, self)
            action.triggered.connect(
                lambda _checked=False, i=index: self.tabs.setCurrentIndex(i)
            )
            engineering_menu.addAction(action)

        ai_menu = menu.addMenu("&AI Assistant")
        ai_action = QAction("Open AI Assistant", self)
        ai_action.triggered.connect(lambda: self.tabs.setCurrentIndex(6))
        ai_menu.addAction(ai_action)

        review_menu = menu.addMenu("&Review")
        for label, severity in (
            ("All Findings", ""), ("Critical", "CRITICAL"), ("High", "HIGH"),
        ):
            action = QAction(label, self)
            action.triggered.connect(
                lambda _checked=False, s=severity: self._filter_review(s)
            )
            review_menu.addAction(action)

        tools_menu = menu.addMenu("&Tools")
        settings_action = QAction("Settings...", self)
        settings_action.triggered.connect(self.open_settings)
        tools_menu.addAction(settings_action)
        diagnostics = QAction("Diagnostics", self)
        diagnostics.triggered.connect(self.show_diagnostics)
        tools_menu.addAction(diagnostics)

        view_menu = menu.addMenu("&View")
        theme_action = QAction("Toggle Theme", self)
        theme_action.triggered.connect(self.toggle_theme)
        view_menu.addAction(theme_action)
        for dock in (self.project_dock, self.properties_dock, self.log_dock):
            view_menu.addAction(dock.toggleViewAction())

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        open_action = QAction("Open", self)
        open_action.triggered.connect(self.open_schematic)
        toolbar.addAction(open_action)

        self.action_analyze = QAction("Run Analysis", self)
        self.action_analyze.triggered.connect(self.run_analysis)
        toolbar.addAction(self.action_analyze)

        self.action_review = QAction("Run Review", self)
        self.action_review.triggered.connect(self.run_analysis)
        toolbar.addAction(self.action_review)

        export_action = QAction("Export Report", self)
        export_action.triggered.connect(self.export_report)
        toolbar.addAction(export_action)

    def _build_status_bar(self) -> None:
        self.status_project = QLabel("No project")
        self.status_pipeline = QLabel("Pipeline: -")
        self.status_findings = QLabel("Findings: -")
        self.status_ai = QLabel("AI: disabled")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(160)
        self.progress.setVisible(False)
        self.statusBar().addWidget(self.status_project)
        self.statusBar().addWidget(self.status_pipeline)
        self.statusBar().addWidget(self.status_findings)
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().addPermanentWidget(self.status_ai)

    def _connect_signals(self) -> None:
        self.project_explorer.item_activated.connect(self._on_tree_activated)
        self.component_explorer.component_selected.connect(self._on_component)
        self.block_explorer.block_selected.connect(self._on_block)
        self.connectivity_explorer.net_selected.connect(self._on_net)
        self.review_dashboard.decision_made.connect(self._on_decision)
        self.review_dashboard.finding_selected.connect(self._on_finding)
        self.ai_assistant.request_submitted.connect(self._on_ai_request)

    # --- actions ----------------------------------------------------------

    def open_schematic(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open KiCad Schematic", "",
            "KiCad Schematic (*.kicad_sch);;All files (*)",
        )
        if not path:
            return
        self._schematic = Path(path)
        self.status_project.setText(f"Project: {self._schematic.stem}")
        self._add_recent(path)
        self.log.info("project", "opened", project_id=self._schematic.stem,
                      path=path)
        # Auto-detect a sibling PCB file.
        sibling = self._schematic.with_suffix(".kicad_pcb")
        if sibling.is_file():
            self._pcb = sibling
            self.log.info("project", "pcb_found", path=str(sibling))

    def open_pcb(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open KiCad PCB", "",
            "KiCad PCB (*.kicad_pcb);;All files (*)",
        )
        if not path:
            return
        self._pcb = Path(path)
        self.log.info("project", "pcb_opened", path=path)

    def open_output_folder(self) -> None:
        if self._outcome is None:
            QMessageBox.information(self, "No analysis", "Run an analysis first.")
            return
        self.report_service.open_report(self._outcome.output_dir)

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            self.settings = dialog.result_settings()
            self.settings_service.settings = self.settings
            try:
                self.settings_service.save()
            except Exception as exc:
                self.log.warning("settings", "save_failed", error=str(exc))
            self.setStyleSheet(stylesheet(self.settings.theme))
            self.log.info("settings", "changed", theme=self.settings.theme)

    def _auto_detect_kicad(self) -> None:
        """Detect kicad-cli when the setting is empty."""
        if self.settings.kicad_cli_path:
            return
        from ..kicad import KiCadError, find_kicad_cli

        try:
            cli = find_kicad_cli(None)
        except KiCadError:
            cli = ""
            for base in (
                Path(r"C:\Program Files\KiCad"),
                Path(r"C:\Program Files (x86)\KiCad"),
            ):
                if not base.is_dir():
                    continue
                for version_dir in sorted(base.iterdir(), reverse=True):
                    candidate = version_dir / "bin" / "kicad-cli.exe"
                    if candidate.is_file():
                        cli = str(candidate)
                        break
                if cli:
                    break
        if cli:
            self.settings.kicad_cli_path = cli
            self.log.info("settings", "kicad_detected", path=cli)

    def _add_recent(self, path: str) -> None:
        if path in self._recent:
            self._recent.remove(path)
        self._recent.insert(0, path)
        self._recent = self._recent[:10]
        self._refresh_recent_menu()

    def _refresh_recent_menu(self) -> None:
        self.recent_menu.clear()
        if not self._recent:
            empty = self.recent_menu.addAction("(empty)")
            empty.setEnabled(False)
            return
        for path in self._recent:
            action = self.recent_menu.addAction(Path(path).name)
            action.setToolTip(path)
            action.triggered.connect(
                lambda _checked=False, p=path: self._open_recent(p)
            )

    def _open_recent(self, path: str) -> None:
        self._schematic = Path(path)
        self.status_project.setText(f"Project: {self._schematic.stem}")
        self._add_recent(path)
        self.log.info("project", "recent_opened", path=path)

    def run_analysis(self) -> None:
        schematic = getattr(self, "_schematic", None)
        if schematic is None:
            QMessageBox.information(
                self, "No project", "Open a KiCad schematic first."
            )
            return
        if self._worker_thread is not None and self._worker_thread.isRunning():
            QMessageBox.information(
                self, "Busy", "An analysis is already running."
            )
            return

        output_dir = Path(self.settings.default_output_dir or "analysis_output")
        request = AnalysisRequest(
            schematic=schematic,
            output_dir=output_dir,
            kicad_cli=self.settings.kicad_cli_path or None,
            disable_ai=not self.settings.ai_enabled,
            project_name=schematic.stem,
            enable_understanding=self.settings.enable_understanding,
            enable_review=self.settings.enable_review,
            pcb_path=getattr(self, "_pcb", None),
        )
        self.action_analyze.setEnabled(False)
        self.status_pipeline.setText("Pipeline: RUNNING")
        self.progress.setVisible(True)
        self.log.info("analysis", "start", project_id=schematic.stem)

        worker = Worker(self.analysis_service.run, request)
        thread = WorkerThread(worker, self)
        worker.finished.connect(self._on_analysis_done)
        worker.failed.connect(self._on_analysis_failed)
        thread.finished.connect(self._cleanup_worker)
        self._worker_thread = thread
        thread.start()

    def _on_analysis_done(self, outcome) -> None:
        self._outcome = outcome
        self.progress.setVisible(False)
        self.status_pipeline.setText(f"Pipeline: {outcome.pipeline_status}")
        self.status_findings.setText(f"Findings: {len(outcome.findings)}")
        self.log.info(
            "analysis", "finish",
            project_id=outcome.context.schematic.stem,
            pipeline_status=outcome.pipeline_status,
        )

        self.project_explorer.populate(outcome)
        self.component_explorer.load(outcome.context)
        self.block_explorer.load(outcome.context.functional_blocks)
        self.connectivity_explorer.load(outcome.context, outcome.findings)
        self.power_tree.load(outcome.context.extras.get("knowledge_graph"))
        self.signal_flow.load(outcome.context.topology)
        self.review_service.load_findings(outcome.findings)
        self.review_dashboard.load(outcome.findings, self.review_service.workflow)
        self.datasheet_browser.load(
            outcome.context.extras.get("component_knowledge", [])
        )
        layout_result = outcome.context.extras.get("layout_result")
        if layout_result is not None:
            self.pcb_workspace.load(layout_result)
        pcb_review_result = outcome.context.extras.get("pcb_review_result")
        if pcb_review_result is not None:
            self.pcb_review_dashboard.load(pcb_review_result)
        autolayout_result = outcome.context.extras.get("autolayout_result")
        if autolayout_result is not None:
            self.autolayout_workspace.load(autolayout_result)
        autorouting_result = outcome.context.extras.get("autorouting_result")
        if autorouting_result is not None:
            self.routing_workspace.load(autorouting_result)
        self.ai_assistant.set_status(
            self.settings.ai_enabled, self.settings.ai_provider,
            self.settings.ai_model,
        )
        self.analysis_finished.emit(outcome)

    def _on_analysis_failed(self, message: str) -> None:
        self.progress.setVisible(False)
        self.status_pipeline.setText("Pipeline: FAILED")
        self.log.error("analysis", "failed", error=message)
        QMessageBox.critical(self, "Analysis failed", message)

    def _cleanup_worker(self) -> None:
        self.action_analyze.setEnabled(True)
        if self._worker_thread is not None:
            self._worker_thread.deleteLater()
            self._worker_thread = None

    def export_report(self) -> None:
        if self._outcome is None:
            QMessageBox.information(self, "No analysis", "Run an analysis first.")
            return
        reports = self.report_service.list_reports(self._outcome.output_dir)
        html = [r for r in reports if r.suffix == ".html"]
        if not html:
            QMessageBox.information(self, "No report", "No HTML report found.")
            return
        self.report_service.open_report(html[0])

    def show_diagnostics(self) -> None:
        from ..kicad import KiCadError, find_kicad_cli

        lines = []
        try:
            cli = find_kicad_cli(self.settings.kicad_cli_path or None)
            lines.append(f"kicad-cli: {cli}")
        except KiCadError as exc:
            lines.append(f"kicad-cli: {exc}")
        lines.append(f"AI: {'enabled' if self.settings.ai_enabled else 'disabled'}")
        lines.append(f"Theme: {self.settings.theme}")
        QMessageBox.information(self, "Diagnostics", "\n".join(lines))

    def toggle_theme(self) -> None:
        self.settings.theme = "light" if self.settings.theme == "dark" else "dark"
        self.setStyleSheet(stylesheet(self.settings.theme))
        self.log.info("settings", "theme_changed", theme=self.settings.theme)

    # --- selection sync ---------------------------------------------------

    def _on_tree_activated(self, kind: str, payload) -> None:
        if kind == "component":
            self._on_component(str(payload))
            self.tabs.setCurrentIndex(0)
        elif kind == "block":
            self._on_block(str(payload))
            self.tabs.setCurrentIndex(1)
        elif kind == "net":
            self._on_net(str(payload))
            self.tabs.setCurrentIndex(2)
        elif kind == "finding":
            self.tabs.setCurrentIndex(5)
        elif kind == "report":
            self.report_service.open_report(Path(str(payload)))

    def _on_component(self, reference: str) -> None:
        if self._outcome is None:
            return
        self.properties.show_component(self._outcome.context, reference)

    def _on_block(self, block_id: str) -> None:
        if self._outcome is None:
            return
        self.properties.show_block(
            self._outcome.context.functional_blocks, block_id
        )

    def _on_net(self, net_name: str) -> None:
        if self._outcome is None:
            return
        self.properties.show_net(self._outcome.context, net_name)

    def _on_finding(self, finding_id: str) -> None:
        self.log.debug("review", "finding_selected", finding_id=finding_id)

    def _on_decision(self, finding_id: str, decision: str) -> None:
        comment = self.review_dashboard.comment.text().strip()
        try:
            self.review_service.decide(
                finding_id, decision, comment=comment, reviewer="user"
            )
        except Exception as exc:
            QMessageBox.warning(self, "Review decision", str(exc))
            return
        self.review_dashboard.comment.clear()
        self.review_dashboard.load(
            self.review_service.findings, self.review_service.workflow
        )

    def _on_ai_request(self, context_kind: str, question: str) -> None:
        if not self.settings.ai_enabled:
            self.ai_assistant.append_message(
                "Assistant",
                "Local AI is disabled. Rule-based findings are available in the "
                "Review tab.",
            )
            return
        self.ai_assistant.append_message(
            "Assistant",
            f"AI request queued (context: {context_kind}). "
            "Connect a local AI runtime to receive an answer.",
        )

    def _filter_review(self, severity: str) -> None:
        self.tabs.setCurrentIndex(5)
        if severity:
            self.review_dashboard.severity_filter.setCurrentText(severity)
        else:
            self.review_dashboard.severity_filter.setCurrentText("All severities")

    # --- lifecycle --------------------------------------------------------

    def closeEvent(self, event) -> None:
        if self._worker_thread is not None and self._worker_thread.isRunning():
            self._worker_thread.cancel()
            self._worker_thread.wait(3000)
        self.schematic_viewer.cleanup()
        self.knowledge_service.close_store()
        self.log.info("app", "shutdown")
        super().closeEvent(event)
