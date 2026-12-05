"""Block rule loading and role mapping (M05)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


class BlockConfigError(ValueError):
    pass


@dataclass
class BlockDefinition:
    id: str
    name: str
    parent: str | None = None


@dataclass
class BlockConfig:
    blocks: dict[str, BlockDefinition] = field(default_factory=dict)
    role_map: dict[str, str] = field(default_factory=dict)

    def children(self, block_id: str) -> list[str]:
        return sorted(
            b.id for b in self.blocks.values() if b.parent == block_id
        )

    def ancestors(self, block_id: str) -> list[str]:
        chain: list[str] = []
        current = self.blocks.get(block_id)
        while current and current.parent:
            chain.append(current.parent)
            current = self.blocks.get(current.parent)
        return chain


def load_block_config(path: Path) -> BlockConfig:
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise BlockConfigError(f"Cannot read block hierarchy config: {exc}") from exc

    if data.get("schema_version") != 1:
        raise BlockConfigError("Block hierarchy config must declare schema_version: 1.")

    blocks: dict[str, BlockDefinition] = {}
    for entry in data.get("blocks", []):
        block_id = str(entry.get("id", "")).strip()
        if not block_id:
            raise BlockConfigError("Block entry without id.")
        blocks[block_id] = BlockDefinition(
            id=block_id,
            name=str(entry.get("name", block_id)),
            parent=entry.get("parent") or None,
        )

    for block in blocks.values():
        if block.parent and block.parent not in blocks:
            raise BlockConfigError(
                f"Block {block.id} references unknown parent {block.parent}."
            )

    role_map = {
        str(role): str(block)
        for role, block in (data.get("role_map") or {}).items()
    }
    for role, block_id in role_map.items():
        if block_id not in blocks:
            raise BlockConfigError(
                f"Role {role} maps to unknown block {block_id}."
            )

    return BlockConfig(blocks=blocks, role_map=role_map)
