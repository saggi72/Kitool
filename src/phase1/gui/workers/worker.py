"""Background worker (M11.10).

Runs heavy work off the UI thread using QThread. Results and errors travel
through signals; the worker never touches widgets directly.
"""
from __future__ import annotations

from typing import Any, Callable

from PyQt6.QtCore import QObject, QThread, pyqtSignal


class Worker(QObject):
    """Runs one callable in a background thread."""

    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(int, str)

    def __init__(self, func: Callable[..., Any], *args, **kwargs) -> None:
        super().__init__()
        self._func = func
        self._args = args
        self._kwargs = kwargs
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def run(self) -> None:
        try:
            result = self._func(*self._args, **self._kwargs)
        except Exception as exc:  # propagate to the UI as a signal
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        if not self._cancelled:
            self.finished.emit(result)


class WorkerThread(QThread):
    """QThread wrapper that owns a Worker and cleans it up."""

    def __init__(self, worker: Worker, parent=None) -> None:
        super().__init__(parent)
        self.worker = worker
        self.worker.moveToThread(self)
        self.started.connect(self.worker.run)
        self.worker.finished.connect(self.quit)
        self.worker.failed.connect(self.quit)

    def cancel(self) -> None:
        self.worker.cancel()
