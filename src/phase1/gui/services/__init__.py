"""GUI service layer (M11.1).

Services wrap the backend so the GUI never calls analysis code directly.
They are plain Python (no Qt import) so they can be tested headless.
"""
from .analysis import AnalysisService, AnalysisRequest
from .knowledge import KnowledgeService
from .log import LogEntry, LogService
from .report import ReportService
from .review import ReviewService
from .settings import AppSettings, SettingsService

__all__ = [
    "AnalysisRequest",
    "AnalysisService",
    "AppSettings",
    "KnowledgeService",
    "LogEntry",
    "LogService",
    "ReportService",
    "ReviewService",
    "SettingsService",
]
