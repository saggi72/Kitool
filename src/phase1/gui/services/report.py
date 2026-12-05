"""Report service (M11.1).

Opens and lists generated reports for the GUI.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .log import LogService


class ReportService:
    """Locates and opens analysis reports."""

    def __init__(self, log: LogService | None = None) -> None:
        self.log = log or LogService()

    def list_reports(self, analysis_dir: Path) -> list[Path]:
        """List report files in an analysis directory."""
        analysis_dir = Path(analysis_dir)
        if not analysis_dir.is_dir():
            return []
        reports = []
        for pattern in ("*.html", "*.json", "*.yaml"):
            reports.extend(analysis_dir.rglob(pattern))
        return sorted(reports)

    def open_report(self, path: Path) -> bool:
        """Open a report with the system default application."""
        path = Path(path)
        if not path.is_file():
            self.log.error("report", "open_failed", path=str(path), reason="missing")
            return False
        try:
            if sys.platform == "win32":
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.run(["open", str(path)], check=False)
            else:
                subprocess.run(["xdg-open", str(path)], check=False)
        except OSError as exc:
            self.log.error("report", "open_failed", path=str(path), error=str(exc))
            return False
        self.log.info("report", "opened", path=str(path))
        return True
