# M11 — KiCad GUI Integration & Engineering Workspace

## Architecture

```
gui/
├── app.py                  application entry point
├── main_window.py          main window, menu, toolbar, docks, status bar
├── theme.py                dark and light stylesheets
├── services/               plain Python, no Qt (testable headless)
│   ├── analysis.py         AnalysisService, AnalysisRequest
│   ├── review.py           ReviewService (findings + decisions)
│   ├── knowledge.py        KnowledgeService (datasheets, rules, store)
│   ├── report.py           ReportService (list and open reports)
│   ├── settings.py         SettingsService (validated JSON settings)
│   └── log.py              LogService (structured, secret-safe)
├── workers/
│   └── worker.py           Worker + WorkerThread (QThread)
└── panels/
    ├── project_explorer.py     navigation tree with search
    ├── component_explorer.py   component table
    ├── block_explorer.py       functional block table
    ├── connectivity.py         net table with power/signal classification
    ├── power_tree.py           power tree and signal flow viewers
    ├── review_dashboard.py     finding table, detail, review actions
    ├── ai_assistant.py         AI chat panel with context selector
    ├── datasheet_browser.py    datasheet parameter table
    ├── schematic_viewer.py     SVG viewer with zoom and pan
    ├── properties.py           detail panel for the selected object
    └── log_panel.py            log viewer with severity filter
```

The GUI never calls analysis code directly: every action goes through a
service. Services are plain Python so they can be tested without a display.

## Main window

- Menu bar: File, Circuit, Engineering, AI Assistant, Review, Tools, View.
- Toolbar: Open, Run Analysis, Run Review, Export Report.
- Left dock: Project Explorer.
- Central tabs: Components, Functional Blocks, Connectivity, Power Tree,
  Signal Flow, Review, AI Assistant, Datasheets, Schematic.
- Right dock: Properties.
- Bottom dock: Output / Log.
- Status bar: project, pipeline status, finding count, AI status.

## Background work

`Worker` runs one callable in a `QThread` and reports through signals
(`finished`, `failed`, `progress`). Widgets are only touched on the UI thread.
Closing the window cancels and waits for a running worker.

## Schematic viewer limitation

KiCad's SVG export does not include reference designators or UUIDs, so direct
component highlighting on the SVG is not possible. The viewer renders the SVG
with zoom and pan, and navigation happens through the component list and
selection sync. The limitation is shown in the panel itself.

## Settings

Settings are stored as JSON and validated before saving. The AI API key is
kept in memory only and never written to disk.

## Logging

Every important action is logged with timestamp, severity, module, event,
project ID and analysis ID. Keys such as `api_key`, `password`, `token` and
`secret` are stripped from log details.

## Running

```bash
phase1 gui
```

Or directly:

```bash
python -m phase1.gui.app
```

## Testing

GUI tests run headless with `pytest-qt`:

```bash
$env:QT_QPA_PLATFORM="offscreen"
python -m pytest tests/test_m11_services.py tests/test_m11_gui.py tests/test_m11_window.py
```

## Limitations

- The schematic viewer cannot highlight components directly on the SVG.
- The AI assistant requires a configured local AI runtime; without it the
  rule-based review remains fully available.
- The GUI does not modify schematics or netlists.
