"""PCB layout preparation package (M12)."""
from .ai_assistant import (
    LayoutAIError,
    LayoutAIResult,
    build_layout_payload,
    parse_layout_review,
    run_layout_assistant,
    validate_layout_review,
)
from .board import (
    BoardGeometry,
    ConnectorPlacement,
    build_board_geometry,
    perimeter_ring,
)
from .component_model import (
    Attribute,
    FootprintModel,
    PCBComponent,
    PadModel,
    build_footprint_model,
)
from .constraints import (
    HARD,
    SOFT,
    ConstraintCollector,
    PlacementConstraint,
    build_constraints,
)
from .engine import LayoutResult, run_layout_preparation
from .grouping import (
    CRITICAL_PLACEMENT_GROUP,
    ELECTRICAL_GROUP,
    FUNCTIONAL_GROUP,
    ComponentGroup,
    GroupCollector,
    build_groups,
)
from .pcb_parser import PCBParserError, ParsedBoard, parse_pcb
from .pcbnew_bridge import PCBNewBridge, PCBNewError
from .priority import PlacementPriority, build_priorities
from .project import PCBProject, load_pcb_project
from .routing import (
    NetClass,
    RoutingRelationship,
    RoutingRequirement,
    build_routing_requirements,
    classify_net,
)
from .specification import (
    LAYOUT_FILES,
    build_layout_specification,
    load_layout_specification,
    write_layout_output,
)
from .validator import LayoutFinding, LayoutValidation, validate_layout
from .zones import (
    DEFAULT_ZONES,
    FunctionalZone,
    ZoneConfigError,
    assign_zones,
    load_zone_config,
)

__all__ = [
    "Attribute",
    "BoardGeometry",
    "CRITICAL_PLACEMENT_GROUP",
    "ComponentGroup",
    "ConnectorPlacement",
    "ConstraintCollector",
    "DEFAULT_ZONES",
    "ELECTRICAL_GROUP",
    "FUNCTIONAL_GROUP",
    "FootprintModel",
    "FunctionalZone",
    "GroupCollector",
    "HARD",
    "LAYOUT_FILES",
    "LayoutAIError",
    "LayoutAIResult",
    "LayoutFinding",
    "LayoutResult",
    "LayoutValidation",
    "NetClass",
    "PCBComponent",
    "PCBParserError",
    "PCBNewBridge",
    "PCBNewError",
    "PCBProject",
    "PadModel",
    "ParsedBoard",
    "PlacementConstraint",
    "PlacementPriority",
    "RoutingRelationship",
    "RoutingRequirement",
    "SOFT",
    "ZoneConfigError",
    "assign_zones",
    "build_board_geometry",
    "build_constraints",
    "build_footprint_model",
    "build_groups",
    "build_layout_payload",
    "build_layout_specification",
    "build_priorities",
    "build_routing_requirements",
    "classify_net",
    "load_layout_specification",
    "load_pcb_project",
    "load_zone_config",
    "parse_layout_review",
    "parse_pcb",
    "perimeter_ring",
    "run_layout_assistant",
    "run_layout_preparation",
    "validate_layout",
    "validate_layout_review",
    "write_layout_output",
]
