"""End-to-end KiCad flow package (M16).

ERC, BOM export and the schematic-to-routed-PCB automation chain.
"""
from .bom import BOMError, BOMReport, BOMRow, parse_bom_csv, run_kicad_bom
from .erc import (
    ERCError,
    ERCItem,
    ERCReport,
    ERCViolation,
    erc_to_findings,
    find_kicad_cli,
    run_kicad_erc,
)
from .flow import (
    COMPLETED,
    FAILED,
    PENDING,
    SKIPPED,
    FlowResult,
    FlowStep,
    open_in_kicad,
    run_flow,
)

__all__ = [
    "BOMError",
    "BOMReport",
    "BOMRow",
    "COMPLETED",
    "ERCError",
    "ERCItem",
    "ERCReport",
    "ERCViolation",
    "FAILED",
    "FlowResult",
    "FlowStep",
    "PENDING",
    "SKIPPED",
    "erc_to_findings",
    "find_kicad_cli",
    "open_in_kicad",
    "parse_bom_csv",
    "run_flow",
    "run_kicad_bom",
    "run_kicad_erc",
]
