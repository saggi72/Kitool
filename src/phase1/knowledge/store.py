"""Knowledge base storage (M09.8).

SQLite database with a schema version and migrations. Stores reusable
knowledge (component specifications, datasheet parameters, engineering rules)
separately from project-specific analysis results, so knowledge can be shared
across projects without mixing project data into the global knowledge.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1

_MIGRATIONS: dict[int, list[str]] = {
    1: [
        """CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS components (
            part_number TEXT PRIMARY KEY,
            manufacturer TEXT,
            category TEXT,
            description TEXT,
            datasheet TEXT,
            provenance TEXT NOT NULL,
            payload TEXT NOT NULL,
            updated_utc TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS datasheet_parameters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            part_number TEXT NOT NULL,
            name TEXT NOT NULL,
            value TEXT,
            unit TEXT,
            group_name TEXT NOT NULL,
            source TEXT,
            page TEXT,
            provenance TEXT NOT NULL,
            UNIQUE(part_number, name, group_name)
        )""",
        """CREATE TABLE IF NOT EXISTS engineering_rules (
            rule_id TEXT PRIMARY KEY,
            version INTEGER NOT NULL,
            category TEXT,
            description TEXT,
            severity TEXT,
            payload TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS analysis_history (
            analysis_id TEXT PRIMARY KEY,
            project TEXT NOT NULL,
            schematic_sha256 TEXT,
            engine_version TEXT,
            analysis_status TEXT,
            created_utc TEXT NOT NULL,
            payload TEXT NOT NULL
        )""",
    ],
}


class KnowledgeStoreError(RuntimeError):
    pass


@dataclass
class KnowledgeStore:
    path: Path

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.row_factory = sqlite3.Row
        self._migrate()

    # --- schema -----------------------------------------------------------

    def _migrate(self) -> None:
        current = self._schema_version()
        for version in sorted(_MIGRATIONS):
            if version <= current:
                continue
            for statement in _MIGRATIONS[version]:
                self._conn.execute(statement)
            self._conn.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES('schema_version', ?)",
                (str(version),),
            )
            self._conn.commit()

    def _schema_version(self) -> int:
        try:
            row = self._conn.execute(
                "SELECT value FROM meta WHERE key = 'schema_version'"
            ).fetchone()
        except sqlite3.OperationalError:
            return 0
        return int(row["value"]) if row else 0

    @property
    def schema_version(self) -> int:
        return self._schema_version()

    def close(self) -> None:
        self._conn.close()

    # --- components -------------------------------------------------------

    def upsert_component(self, entry: dict) -> None:
        part = str(entry.get("part_number", "")).strip()
        if not part:
            raise KnowledgeStoreError("Component entry without part_number.")
        self._conn.execute(
            """INSERT INTO components
               (part_number, manufacturer, category, description, datasheet,
                provenance, payload, updated_utc)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(part_number) DO UPDATE SET
                 manufacturer=excluded.manufacturer,
                 category=excluded.category,
                 description=excluded.description,
                 datasheet=excluded.datasheet,
                 provenance=excluded.provenance,
                 payload=excluded.payload,
                 updated_utc=excluded.updated_utc""",
            (
                part,
                str(entry.get("manufacturer", "")),
                str(entry.get("category", "")),
                str(entry.get("description", "")),
                str(entry.get("datasheet", "")),
                str(entry.get("provenance", "USER_DEFINED")),
                json.dumps(entry, ensure_ascii=False),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self._conn.commit()

    def get_component(self, part_number: str) -> dict | None:
        row = self._conn.execute(
            "SELECT payload FROM components WHERE part_number = ?",
            (part_number.strip(),),
        ).fetchone()
        return json.loads(row["payload"]) if row else None

    def component_count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) AS n FROM components").fetchone()["n"]

    # --- datasheet parameters --------------------------------------------

    def add_parameter(
        self, part_number: str, name: str, value, unit: str,
        group_name: str, source: str = "", page: str = "",
        provenance: str = "DATASHEET_VERIFIED",
    ) -> None:
        self._conn.execute(
            """INSERT INTO datasheet_parameters
               (part_number, name, value, unit, group_name, source, page, provenance)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(part_number, name, group_name) DO UPDATE SET
                 value=excluded.value, unit=excluded.unit, source=excluded.source,
                 page=excluded.page, provenance=excluded.provenance""",
            (part_number, name, str(value), unit, group_name, source, page, provenance),
        )
        self._conn.commit()

    def get_parameters(self, part_number: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT name, value, unit, group_name, source, page, provenance "
            "FROM datasheet_parameters WHERE part_number = ? ORDER BY group_name, name",
            (part_number,),
        ).fetchall()
        return [dict(row) for row in rows]

    # --- engineering rules ------------------------------------------------

    def upsert_rule(self, rule: dict) -> None:
        rule_id = str(rule.get("id", "")).strip()
        if not rule_id:
            raise KnowledgeStoreError("Rule entry without id.")
        self._conn.execute(
            """INSERT INTO engineering_rules
               (rule_id, version, category, description, severity, payload)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(rule_id) DO UPDATE SET
                 version=excluded.version, category=excluded.category,
                 description=excluded.description, severity=excluded.severity,
                 payload=excluded.payload""",
            (
                rule_id,
                int(rule.get("version", 1)),
                str(rule.get("category", "")),
                str(rule.get("description", "")),
                str(rule.get("severity", "WARNING")),
                json.dumps(rule, ensure_ascii=False),
            ),
        )
        self._conn.commit()

    def get_rule(self, rule_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT payload FROM engineering_rules WHERE rule_id = ?", (rule_id,)
        ).fetchone()
        return json.loads(row["payload"]) if row else None

    # --- analysis history -------------------------------------------------

    def record_analysis(self, record: dict) -> None:
        analysis_id = str(record.get("analysis_id", "")).strip()
        if not analysis_id:
            raise KnowledgeStoreError("Analysis record without analysis_id.")
        self._conn.execute(
            """INSERT OR REPLACE INTO analysis_history
               (analysis_id, project, schematic_sha256, engine_version,
                analysis_status, created_utc, payload)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                analysis_id,
                str(record.get("project", "")),
                str(record.get("schematic_sha256", "")),
                str(record.get("engine_version", "")),
                str(record.get("analysis_status", "")),
                datetime.now(timezone.utc).isoformat(),
                json.dumps(record, ensure_ascii=False),
            ),
        )
        self._conn.commit()

    def history(self, project: str | None = None) -> list[dict]:
        if project:
            rows = self._conn.execute(
                "SELECT payload FROM analysis_history WHERE project = ? "
                "ORDER BY created_utc DESC", (project,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT payload FROM analysis_history ORDER BY created_utc DESC"
            ).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    # --- import / export --------------------------------------------------

    def export_json(self) -> dict:
        components = [
            json.loads(row["payload"])
            for row in self._conn.execute("SELECT payload FROM components")
        ]
        rules = [
            json.loads(row["payload"])
            for row in self._conn.execute("SELECT payload FROM engineering_rules")
        ]
        return {
            "schema_version": self.schema_version,
            "components": components,
            "rules": rules,
        }

    def import_json(self, data: dict) -> dict:
        if data.get("schema_version") != SCHEMA_VERSION:
            raise KnowledgeStoreError(
                f"Import schema_version {data.get('schema_version')} "
                f"does not match {SCHEMA_VERSION}."
            )
        imported = {"components": 0, "rules": 0}
        for entry in data.get("components", []):
            self.upsert_component(entry)
            imported["components"] += 1
        for rule in data.get("rules", []):
            self.upsert_rule(rule)
            imported["rules"] += 1
        return imported
