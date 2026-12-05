"""PCB layout preparation orchestrator (M12.1-M12.11).

Runs the full preparation: PCB project, component model, zones, groups, board
geometry, constraints, routing requirements, priorities, validation and the
optional AI assistant.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .ai_assistant import LayoutAIResult, build_layout_payload, run_layout_assistant
from .board import BoardGeometry, build_board_geometry
from .component_model import PCBComponent
from .constraints import PlacementConstraint, build_constraints
from .grouping import ComponentGroup, build_groups
from .pcbnew_bridge import PCBNewBridge
from .priority import PlacementPriority, build_priorities
from .project import PCBProject, load_pcb_project
from .routing import build_routing_requirements
from .specification import build_layout_specification
from .validator import LayoutValidation, validate_layout
from .zones import FunctionalZone, assign_zones


@dataclass
class LayoutResult:
    pcb_project: PCBProject
    components: list[PCBComponent] = field(default_factory=list)
    zones: list[FunctionalZone] = field(default_factory=list)
    groups: list[ComponentGroup] = field(default_factory=list)
    board: BoardGeometry = field(default_factory=BoardGeometry)
    constraints: list[PlacementConstraint] = field(default_factory=list)
    routing: dict = field(default_factory=dict)
    priorities: list[PlacementPriority] = field(default_factory=list)
    validation: LayoutValidation = field(default_factory=LayoutValidation)
    specification: dict = field(default_factory=dict)
    ai_result: LayoutAIResult | None = None

    def to_dict(self) -> dict:
        return {
            "schema_version": 1,
            "mode": self.pcb_project.mode,
            "component_count": len(self.components),
            "zone_count": len(self.zones),
            "group_count": len(self.groups),
            "constraint_count": len(self.constraints),
            "validation_status": self.validation.status,
            "can_handoff": self.validation.can_handoff,
            "ai_status": self.ai_result.status if self.ai_result else "DISABLED",
        }


def run_layout_preparation(
    context,
    pcb_path: Path | None = None,
    bridge: PCBNewBridge | None = None,
    ai_config=None,
    ai_provider=None,
) -> LayoutResult:
    """Run the full PCB layout preparation."""
    pcb_project = load_pcb_project(
        context.data.components, pcb_path, bridge=bridge
    )
    components = pcb_project.components

    zones = assign_zones(components, context)
    groups = build_groups(context)
    board = build_board_geometry(pcb_project, components)
    constraints = build_constraints(components, board, groups, zones)
    routing = build_routing_requirements(context, pcb_project)
    priorities = build_priorities(components, context, groups)
    validation = validate_layout(components, zones, constraints, routing, board)

    specification = build_layout_specification(
        pcb_project, zones, groups, board, constraints, routing,
        priorities, validation,
        schematic_path=Path(context.schematic),
        pcb_path=Path(pcb_path) if pcb_path else None,
    )

    ai_result = None
    if ai_config is not None and ai_config.enabled:
        payload = build_layout_payload(specification)
        ai_result = run_layout_assistant(
            ai_config,
            payload,
            component_refs={c.reference for c in components},
            net_names={n.name for n in context.data.nets},
            zone_ids={z.zone_id for z in zones},
            constraint_ids={c.constraint_id for c in constraints},
            provider=ai_provider,
        )

    return LayoutResult(
        pcb_project=pcb_project,
        components=components,
        zones=zones,
        groups=groups,
        board=board,
        constraints=constraints,
        routing=routing,
        priorities=priorities,
        validation=validation,
        specification=specification,
        ai_result=ai_result,
    )
