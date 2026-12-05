"""M09 datasheet integration tests: database loading, enrichment, conflicts."""
from pathlib import Path

import pytest

from phase1.kicad import parse_netlist_xml
from phase1.knowledge import (
    DATASHEET_VERIFIED,
    UNKNOWN,
    USER_DEFINED,
    ComponentDatabase,
    DatasheetError,
    EvidenceStore,
    build_component_knowledge,
    datasheet_provenance,
    enrich_components,
    load_component_database,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _knowledge(name="stm32_can"):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    store = EvidenceStore()
    return build_component_knowledge(data.components, store)


def _db(tmp_path, text, filename="db.yaml"):
    path = tmp_path / filename
    path.write_text(text, encoding="utf-8")
    return path


DATABASE_YAML = """schema_version: 1
components:
  - part_number: MCP2551
    manufacturer: Microchip
    category: CAN_TRANSCEIVER
    description: High-speed CAN transceiver
    datasheet: mcp2551.pdf
    recommended_operating:
      - name: supply_voltage
        value: 5.0
        unit: V
        page: "3"
    absolute_maximum_ratings:
      - name: supply_voltage_max
        value: 6.0
        unit: V
        page: "2"
    electrical_characteristics:
      - name: data_rate
        value: 1
        unit: Mbps
        page: "1"
    operating_modes: [normal, standby]
    protection_features: [thermal_shutdown]
"""


def test_load_component_database(tmp_path):
    path = _db(tmp_path, DATABASE_YAML)
    db = load_component_database(path)
    entry = db.lookup("MCP2551")
    assert entry is not None
    assert entry["manufacturer"] == "Microchip"


def test_load_component_database_json(tmp_path):
    path = _db(tmp_path, '{"schema_version": 1, "components": '
                        '[{"part_number": "X1", "manufacturer": "ACME"}]}', "db.json")
    db = load_component_database(path)
    assert db.lookup("x1")["manufacturer"] == "ACME"


def test_load_component_database_rejects_bad_schema(tmp_path):
    path = _db(tmp_path, "schema_version: 2\ncomponents: []\n")
    with pytest.raises(DatasheetError, match="schema_version"):
        load_component_database(path)


def test_load_component_database_rejects_missing_part(tmp_path):
    path = _db(tmp_path, "schema_version: 1\ncomponents:\n  - manufacturer: X\n")
    with pytest.raises(DatasheetError, match="part_number"):
        load_component_database(path)


def test_enrich_components_applies_datasheet(tmp_path):
    knowledge = _knowledge()
    db = load_component_database(_db(tmp_path, DATABASE_YAML))
    enrich_components(knowledge, db)
    u2 = next(k for k in knowledge if k.reference == "U2")
    assert u2.provenance == DATASHEET_VERIFIED
    assert u2.manufacturer == "Microchip"
    assert u2.category == "CAN_TRANSCEIVER"
    assert u2.recommended_operating[0].value == 5.0
    assert u2.recommended_operating[0].unit == "V"
    assert u2.recommended_operating[0].page == "3"
    assert u2.absolute_maximum_ratings[0].value == 6.0
    assert u2.operating_modes == ["normal", "standby"]


def test_maximum_rating_kept_separate_from_operating(tmp_path):
    knowledge = _knowledge()
    db = load_component_database(_db(tmp_path, DATABASE_YAML))
    enrich_components(knowledge, db)
    u2 = next(k for k in knowledge if k.reference == "U2")
    operating_names = {p.name for p in u2.recommended_operating}
    maximum_names = {p.name for p in u2.absolute_maximum_ratings}
    assert not (operating_names & maximum_names)


def test_components_without_datasheet_stay_unknown(tmp_path):
    knowledge = _knowledge()
    db = load_component_database(_db(tmp_path, DATABASE_YAML))
    enrich_components(knowledge, db)
    u1 = next(k for k in knowledge if k.reference == "U1")
    assert u1.provenance != DATASHEET_VERIFIED
    assert u1.recommended_operating == []


def test_user_database_has_lower_priority(tmp_path):
    knowledge = _knowledge()
    datasheet_db = load_component_database(_db(tmp_path, DATABASE_YAML))
    user_db = load_component_database(_db(tmp_path, """schema_version: 1
components:
  - part_number: MCP2551
    manufacturer: WrongVendor
  - part_number: STM32F103C8T6
    manufacturer: STMicroelectronics
    category: MCU
""", "user.yaml"))
    enrich_components(knowledge, datasheet_db, user_db)
    u2 = next(k for k in knowledge if k.reference == "U2")
    assert u2.manufacturer == "Microchip"  # datasheet wins
    u1 = next(k for k in knowledge if k.reference == "U1")
    assert u1.provenance == USER_DEFINED
    assert u1.manufacturer == "STMicroelectronics"


def test_conflicting_entries_produce_conflict_records(tmp_path):
    knowledge = _knowledge()
    datasheet_db = load_component_database(_db(tmp_path, DATABASE_YAML))
    user_db = load_component_database(_db(tmp_path, """schema_version: 1
components:
  - part_number: MCP2551
    manufacturer: OtherVendor
""", "user.yaml"))
    conflicts = enrich_components(knowledge, datasheet_db, user_db)
    assert conflicts
    assert conflicts[0].part_number == "MCP2551"
    assert conflicts[0].field == "manufacturer"
    assert conflicts[0].status == "NEEDS_REVIEW"


def test_datasheet_provenance_summary(tmp_path):
    knowledge = _knowledge()
    db = load_component_database(_db(tmp_path, DATABASE_YAML))
    enrich_components(knowledge, db)
    summary = datasheet_provenance(knowledge)
    assert summary["component_count"] == len(knowledge)
    assert summary["datasheet_verified"] == 1
    assert summary["without_datasheet"] == len(knowledge) - 1


def test_missing_database_returns_empty():
    db = load_component_database(None)
    assert db.entries == {}
    assert db.lookup("ANY") is None
