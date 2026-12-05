"""Structured logging service (M11.13).

Every important action is logged with timestamp, severity, module, event,
project ID and analysis ID. Secrets are never logged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

DEBUG = "DEBUG"
INFO = "INFO"
WARNING = "WARNING"
ERROR = "ERROR"

SEVERITIES = {DEBUG, INFO, WARNING, ERROR}

# Keys that must never appear in a log entry.
_SECRET_KEYS = {"api_key", "password", "token", "secret", "authorization"}


@dataclass
class LogEntry:
    timestamp: str
    severity: str
    module: str
    event: str
    project_id: str = ""
    analysis_id: str = ""
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "severity": self.severity,
            "module": self.module,
            "event": self.event,
            "project_id": self.project_id,
            "analysis_id": self.analysis_id,
            "details": dict(self.details),
        }

    def format(self) -> str:
        parts = [self.timestamp, self.severity, self.module, self.event]
        if self.project_id:
            parts.append(f"project={self.project_id}")
        if self.analysis_id:
            parts.append(f"analysis={self.analysis_id}")
        if self.details:
            safe = {
                k: v for k, v in self.details.items()
                if k.lower() not in _SECRET_KEYS
            }
            if safe:
                parts.append(str(safe))
        return " | ".join(parts)


class LogService:
    """Collects log entries and notifies subscribers."""

    def __init__(self, log_file: Path | None = None) -> None:
        self._entries: list[LogEntry] = []
        self._subscribers: list[Callable[[LogEntry], None]] = []
        self._log_file = Path(log_file) if log_file else None
        if self._log_file is not None:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)

    def subscribe(self, callback: Callable[[LogEntry], None]) -> None:
        self._subscribers.append(callback)

    def log(
        self,
        severity: str,
        module: str,
        event: str,
        project_id: str = "",
        analysis_id: str = "",
        **details,
    ) -> LogEntry:
        severity = severity.upper()
        if severity not in SEVERITIES:
            severity = INFO
        entry = LogEntry(
            timestamp=datetime.now(timezone.utc).isoformat(),
            severity=severity,
            module=module,
            event=event,
            project_id=project_id,
            analysis_id=analysis_id,
            details=details,
        )
        self._entries.append(entry)
        if self._log_file is not None:
            try:
                with self._log_file.open("a", encoding="utf-8") as handle:
                    handle.write(entry.format() + "\n")
            except OSError:
                pass
        for callback in self._subscribers:
            try:
                callback(entry)
            except Exception:
                pass
        return entry

    def debug(self, module: str, event: str, **kwargs) -> LogEntry:
        return self.log(DEBUG, module, event, **kwargs)

    def info(self, module: str, event: str, **kwargs) -> LogEntry:
        return self.log(INFO, module, event, **kwargs)

    def warning(self, module: str, event: str, **kwargs) -> LogEntry:
        return self.log(WARNING, module, event, **kwargs)

    def error(self, module: str, event: str, **kwargs) -> LogEntry:
        return self.log(ERROR, module, event, **kwargs)

    def entries(self, severity: str | None = None) -> list[LogEntry]:
        if severity is None:
            return list(self._entries)
        return [e for e in self._entries if e.severity == severity]

    def clear(self) -> None:
        self._entries.clear()
