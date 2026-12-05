"""Waiver support (M08).

A waiver marks a known, accepted finding so it no longer affects the overall
analysis status. Waivers never delete findings: the finding keeps its evidence
and gains a waiver record.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from .findings import WAIVED


class WaiverError(ValueError):
    pass


@dataclass
class Waiver:
    rule_id: str
    subject: str = ""
    reason: str = ""
    approved_by: str = ""
    date: str = ""


def load_waivers(path: Path | None) -> list[Waiver]:
    if path is None:
        return []
    path = Path(path)
    if not path.is_file():
        raise WaiverError(f"Waiver file does not exist: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise WaiverError(f"Cannot read waiver file: {exc}") from exc
    if data.get("schema_version") != 1:
        raise WaiverError("Waiver file must declare schema_version: 1.")

    waivers: list[Waiver] = []
    for entry in data.get("waivers", []):
        if not isinstance(entry, dict):
            raise WaiverError("Waiver entry must be a mapping.")
        rule_id = str(entry.get("rule_id", "")).strip()
        if not rule_id:
            raise WaiverError("Waiver entry without rule_id.")
        waivers.append(Waiver(
            rule_id=rule_id,
            subject=str(entry.get("subject", "")).strip(),
            reason=str(entry.get("reason", "")),
            approved_by=str(entry.get("approved_by", "")),
            date=str(entry.get("date", "")),
        ))
    return waivers


def apply_waivers(findings, waivers: list[Waiver]) -> int:
    """Mark matching findings WAIVED. Returns the number of findings waived."""
    applied = 0
    for finding in findings:
        for waiver in waivers:
            if finding.rule_id != waiver.rule_id:
                continue
            if waiver.subject and finding.subject != waiver.subject:
                continue
            finding.status = WAIVED
            evidence = finding.evidence if isinstance(finding.evidence, dict) else {}
            finding.evidence = {
                **evidence,
                "waiver": {
                    "reason": waiver.reason,
                    "approved_by": waiver.approved_by,
                    "date": waiver.date,
                },
            }
            applied += 1
            break
    return applied
