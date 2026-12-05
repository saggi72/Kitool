"""Functional block analyzer package (M05)."""
from .classifier import BlockAssignment, classify_blocks
from .hierarchy import BlockRecord, build_hierarchy
from .rules import BlockConfig, BlockConfigError, BlockDefinition, load_block_config

__all__ = [
    "BlockAssignment",
    "BlockConfig",
    "BlockConfigError",
    "BlockDefinition",
    "BlockRecord",
    "build_hierarchy",
    "classify_blocks",
    "load_block_config",
]
