"""M09 knowledge base storage tests: SQLite schema, migration, import/export."""
from pathlib import Path

import pytest

from phase1.knowledge import (
    SCHEMA_VERSION,
    KnowledgeStore,
    KnowledgeStoreError,
)


@pytest.fixture
def store(tmp_path):
    db = KnowledgeStore(tmp_path / "knowledge.db")
    yield db
    db.close()


def test_store_creates_schema(store):
    assert store.schema_version == SCHEMA_VERSION
    assert store.component_count() == 0


def test_store_upsert_and_get_component(store):
    store.upsert_component({
        "part_number": "MCP2551",
        "manufacturer": "Microchip",
        "category": "CAN_TRANSCEIVER",
        "provenance": "DATASHEET_VERIFIED",
    })
    entry = store.get_component("MCP2551")
    assert entry["manufacturer"] == "Microchip"
    assert store.component_count() == 1


def test_store_upsert_is_idempotent(store):
    entry = {"part_number": "X1", "manufacturer": "A"}
    store.upsert_component(entry)
    entry["manufacturer"] = "B"
    store.upsert_component(entry)
    assert store.component_count() == 1
    assert store.get_component("X1")["manufacturer"] == "B"


def test_store_rejects_component_without_part_number(store):
    with pytest.raises(KnowledgeStoreError, match="part_number"):
        store.upsert_component({"manufacturer": "X"})


def test_store_datasheet_parameters(store):
    store.add_parameter("MCP2551", "supply_voltage", 5.0, "V",
                        "recommended_operating", source="mcp2551.pdf", page="3")
    store.add_parameter("MCP2551", "supply_voltage_max", 6.0, "V",
                        "absolute_maximum_ratings", source="mcp2551.pdf", page="2")
    params = store.get_parameters("MCP2551")
    assert len(params) == 2
    groups = {p["group_name"] for p in params}
    assert groups == {"recommended_operating", "absolute_maximum_ratings"}


def test_store_parameter_unique_key(store):
    store.add_parameter("X1", "vout", 3.3, "V", "recommended_operating")
    store.add_parameter("X1", "vout", 3.4, "V", "recommended_operating")
    params = store.get_parameters("X1")
    assert len(params) == 1
    assert params[0]["value"] == "3.4"


def test_store_engineering_rules(store):
    store.upsert_rule({
        "id": "KN-CAN-001", "version": 1, "category": "COMMUNICATION",
        "description": "CAN termination", "severity": "WARNING",
    })
    rule = store.get_rule("KN-CAN-001")
    assert rule["severity"] == "WARNING"


def test_store_rejects_rule_without_id(store):
    with pytest.raises(KnowledgeStoreError, match="id"):
        store.upsert_rule({"version": 1})


def test_store_analysis_history(store):
    store.record_analysis({
        "analysis_id": "20261205T000000Z_abc",
        "project": "board",
        "schematic_sha256": "a" * 64,
        "engine_version": "0.2.0",
        "analysis_status": "WARNING",
    })
    history = store.history("board")
    assert len(history) == 1
    assert history[0]["analysis_id"] == "20261205T000000Z_abc"


def test_store_export_import_roundtrip(store, tmp_path):
    store.upsert_component({"part_number": "X1", "manufacturer": "A"})
    store.upsert_rule({"id": "R1", "version": 1, "severity": "INFO"})
    exported = store.export_json()
    assert exported["schema_version"] == SCHEMA_VERSION

    other = KnowledgeStore(tmp_path / "other.db")
    try:
        imported = other.import_json(exported)
        assert imported == {"components": 1, "rules": 1}
        assert other.get_component("X1")["manufacturer"] == "A"
        assert other.get_rule("R1")["severity"] == "INFO"
    finally:
        other.close()


def test_store_import_rejects_version_mismatch(store):
    with pytest.raises(KnowledgeStoreError, match="schema_version"):
        store.import_json({"schema_version": 99, "components": []})


def test_store_persists_across_reopen(tmp_path):
    path = tmp_path / "persist.db"
    first = KnowledgeStore(path)
    first.upsert_component({"part_number": "P1", "manufacturer": "M"})
    first.close()

    second = KnowledgeStore(path)
    try:
        assert second.get_component("P1")["manufacturer"] == "M"
        assert second.schema_version == SCHEMA_VERSION
    finally:
        second.close()
