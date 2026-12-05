"""Pin Logic YAML loader with duplicate-key detection and provenance (M02)."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .schema import SCHEMA_VERSION


class PinLogicError(ValueError):
    pass


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that records duplicate mapping keys instead of dropping them."""

    def __init__(self, stream):
        super().__init__(stream)
        self.duplicate_keys: list[str] = []


def _construct_mapping(loader: _UniqueKeyLoader, node, deep: bool = False):
    loader.flatten_mapping(node)
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            loader.duplicate_keys.append(str(key))
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping
)


@dataclass
class PinLogicDocument:
    schema_version: int = SCHEMA_VERSION
    components: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    duplicate_keys: list[str] = field(default_factory=list)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_pin_logic(path: Path | None) -> PinLogicDocument:
    """Load and schema-check a Pin Logic YAML file.

    Raises PinLogicError when the file cannot be read or violates the schema.
    Duplicate mapping keys are reported through the returned document.
    """
    if path is None:
        return PinLogicDocument(provenance={"path": None, "sha256": None})

    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PinLogicError(f"Cannot read Pin Logic YAML: {exc}") from exc

    loader = _UniqueKeyLoader(text)
    try:
        data = loader.get_single_data()
    except yaml.YAMLError as exc:
        raise PinLogicError(f"Cannot parse Pin Logic YAML: {exc}") from exc
    finally:
        loader.dispose()

    if not isinstance(data, dict):
        raise PinLogicError("Pin Logic must be a mapping with schema_version: 1.")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise PinLogicError(
            f"Pin Logic must declare schema_version: {SCHEMA_VERSION}."
        )
    components = data.get("components", {})
    if not isinstance(components, dict):
        raise PinLogicError("'components' must be a mapping.")

    return PinLogicDocument(
        schema_version=SCHEMA_VERSION,
        components=components,
        provenance={
            "path": str(path.resolve()),
            "sha256": _sha256(path),
            "loaded_utc": datetime.now(timezone.utc).isoformat(),
        },
        duplicate_keys=loader.duplicate_keys,
    )
