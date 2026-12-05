"""Manifest construction (M07).

The manifest records engine version, KiCad version, AI provider/model, input
and configuration hashes, timestamp, module versions and analysis status.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

MODULE_VERSIONS = {
    "parser": "1.0.0",
    "pin_logic": "1.0.0",
    "circuit": "1.0.0",
    "graph": "1.0.0",
    "blocks": "1.0.0",
    "ai": "1.0.0",
    "validation": "1.0.0",
    "reporting": "1.0.0",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def config_hash(config_dir: Path) -> str:
    """Stable hash over every YAML file in the configuration directory."""
    h = hashlib.sha256()
    for path in sorted(Path(config_dir).glob("*.yaml")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def build_manifest(
    engine_version: str,
    schematic: Path,
    config_dir: Path,
    kicad_version: str,
    analysis_status: str,
    ai_result=None,
    pin_logic_path: Path | None = None,
    outputs: list[str] | None = None,
) -> dict:
    return {
        "schema_version": 1,
        "engine_version": engine_version,
        "module_versions": dict(MODULE_VERSIONS),
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "input": {
            "schematic": str(Path(schematic).resolve()),
            "sha256": sha256_file(schematic),
        },
        "pin_logic": ({
            "path": str(Path(pin_logic_path).resolve()),
            "sha256": sha256_file(pin_logic_path),
        } if pin_logic_path else None),
        "configuration": {
            "dir": str(Path(config_dir).resolve()),
            "sha256": config_hash(config_dir),
        },
        "kicad_version": kicad_version,
        "ai": {
            "enabled": bool(ai_result.enabled) if ai_result else False,
            "provider": ai_result.provider if ai_result else "",
            "model": ai_result.model if ai_result else "",
            "status": ai_result.status if ai_result else "DISABLED",
        },
        "analysis_status": analysis_status,
        "outputs": outputs or [],
    }
