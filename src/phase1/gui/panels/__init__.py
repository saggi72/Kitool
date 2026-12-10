"""GUI panels package (M11.2-M11.9)."""
from .ai_assistant import AIAssistant
from .autolayout import AutoLayoutWorkspace
from .block_explorer import BlockExplorer
from .component_explorer import ComponentExplorer
from .connectivity import ConnectivityExplorer
from .datasheet_browser import DatasheetBrowser
from .log_panel import LogPanel
from .pcb_review import PCBReviewDashboard
from .placement_feedback import PlacementFeedbackPanel
from .pcb_workspace import PCBWorkspace
from .power_tree import PowerTreeViewer, SignalFlowViewer
from .project_explorer import ProjectExplorer
from .properties import PropertiesPanel
from .review_dashboard import ReviewDashboard
from .routing import RoutingWorkspace
from .schematic_viewer import SchematicViewer
from .vision_inspector import VisionInspector

__all__ = [
    "AIAssistant",
    "AutoLayoutWorkspace",
    "BlockExplorer",
    "ComponentExplorer",
    "ConnectivityExplorer",
    "DatasheetBrowser",
    "LogPanel",
    "PCBReviewDashboard",
    "PlacementFeedbackPanel",
    "PCBWorkspace",
    "PowerTreeViewer",
    "ProjectExplorer",
    "PropertiesPanel",
    "ReviewDashboard",
    "RoutingWorkspace",
    "SchematicViewer",
    "SignalFlowViewer",
    "VisionInspector",
]
