"""Knowledge service (M11.9).

Queries the engineering knowledge base and datasheet database for the GUI.
"""
from __future__ import annotations

from pathlib import Path

from ...knowledge import (
    ComponentDatabase,
    KnowledgeStore,
    load_component_database,
    load_knowledge_rules,
)
from .log import LogService


class KnowledgeService:
    """Read-only access to component knowledge and datasheets."""

    def __init__(self, log: LogService | None = None) -> None:
        self.log = log or LogService()
        self._database: ComponentDatabase | None = None
        self._store: KnowledgeStore | None = None
        self._rules: list = []

    def load_database(self, path: Path | None) -> ComponentDatabase:
        self._database = load_component_database(path)
        self.log.info(
            "knowledge", "database_loaded",
            entries=len(self._database.entries),
        )
        return self._database

    def load_rules(self, path: Path | None) -> list:
        self._rules = load_knowledge_rules(path)
        self.log.info("knowledge", "rules_loaded", count=len(self._rules))
        return self._rules

    def open_store(self, path: Path) -> KnowledgeStore:
        if self._store is not None:
            self._store.close()
        self._store = KnowledgeStore(path)
        self.log.info("knowledge", "store_opened", path=str(path))
        return self._store

    def close_store(self) -> None:
        if self._store is not None:
            self._store.close()
            self._store = None

    @property
    def database(self) -> ComponentDatabase | None:
        return self._database

    @property
    def rules(self) -> list:
        return list(self._rules)

    def lookup_component(self, part_number: str) -> dict | None:
        if self._database is None:
            return None
        return self._database.lookup(part_number)

    def component_parameters(self, part_number: str) -> list[dict]:
        if self._store is None:
            return []
        return self._store.get_parameters(part_number)

    def search_components(self, query: str) -> list[dict]:
        """Search the datasheet database by part number or manufacturer."""
        if self._database is None:
            return []
        query = query.strip().upper()
        if not query:
            return list(self._database.entries.values())
        results = []
        for part, entry in self._database.entries.items():
            haystack = f"{part} {entry.get('manufacturer', '')}".upper()
            if query in haystack:
                results.append(entry)
        return results
