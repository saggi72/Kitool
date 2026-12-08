"""M09 knowledge model tests: evidence, component knowledge, functions, relationships."""
from pathlib import Path

import pytest

from phase1.blocks import build_hierarchy, classify_blocks, load_block_config
from phase1.circuit import analyze_topology
from phase1.circuit.helpers import CircuitContext
from phase1.kicad import parse_netlist_xml
from phase1.knowledge import (
    DATASHEET_VERIFIED,
    LIBRARY_DERIVED,
    RELATIONSHIP_KINDS,
    UNKNOWN,
    EvidenceStore,
    build_component_knowledge,
    build_functions,
    build_relationships,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _load(name="stm32_can"):
    data = parse_netlist_xml(FIXTURES / f"{name}.xml")
    topology = analyze_topology(data.components, data.nets)
    ctx = CircuitContext(data.components, data.nets)
    config = load_block_config(ROOT / "src" / "phase1" / "config" / "block_hierarchy.yaml")
    assignments = classify_blocks(data.components, topology, config)
    blocks = build_hierarchy(data.components, data.nets, assignments, config)
    return data, topology, ctx, blocks


# --- evidence -------------------------------------------------------------

def test_evidence_store_assigns_unique_ids():
    store = EvidenceStore()
    first = store.add("RULE", "test", "X1", "first")
    second = store.add("RULE", "test", "X1", "second")
    assert first != second
    assert store.get(first).description == "first"
    assert len(store.all()) == 2


def test_evidence_store_serializes():
    store = EvidenceStore()
    store.add("PARSER", "kicad", "U1", "parsed", confidence=0.9)
    data = store.to_dict()
    assert data["schema_version"] == 1
    assert data["record_count"] == 1
    assert data["records"][0]["evidence_id"].startswith("EV-PARSER-U1")


# --- component knowledge --------------------------------------------------

def test_component_knowledge_from_parser_data():
    data, _, _, _ = _load()
    store = EvidenceStore()
    knowledge = build_component_knowledge(data.components, store)
    assert len(knowledge) == len(data.components)
    u1 = next(k for k in knowledge if k.reference == "U1")
    assert u1.value == "STM32F103C8T6"
    assert u1.provenance == LIBRARY_DERIVED
    assert u1.evidence_ids
    assert u1.pin_functions


def test_component_knowledge_unknown_without_libpart():
    data, _, _, _ = _load("edge_cases")
    store = EvidenceStore()
    knowledge = build_component_knowledge(data.components, store)
    u6 = next(k for k in knowledge if k.reference == "U6")
    assert u6.provenance == UNKNOWN
    assert u6.review_status == "NEEDS_REVIEW"


def test_component_knowledge_never_invents_parameters():
    data, _, _, _ = _load()
    store = EvidenceStore()
    knowledge = build_component_knowledge(data.components, store)
    for k in knowledge:
        # No datasheet was loaded, so no electrical parameters may exist.
        assert k.electrical_characteristics == []
        assert k.absolute_maximum_ratings == []
        assert k.recommended_operating == []
        assert k.provenance != DATASHEET_VERIFIED


# --- functions ------------------------------------------------------------

def test_functions_group_insights():
    data, topology, _, blocks = _load()
    store = EvidenceStore()
    functions = build_functions(topology, blocks, store)
    ids = {f.function_id for f in functions}
    assert "MCU_CONTROL" in ids
    assert "CAN" in ids
    for function in functions:
        assert function.evidence_ids
        assert function.review_status in {"SUGGESTED", "NEEDS_REVIEW"}


def test_functions_have_main_components():
    data, topology, _, blocks = _load()
    store = EvidenceStore()
    functions = build_functions(topology, blocks, store)
    can = next(f for f in functions if f.function_id == "CAN")
    assert "U2" in can.main_components


# --- relationships --------------------------------------------------------

def test_relationship_kinds_are_defined():
    assert len(RELATIONSHIP_KINDS) == 12
    assert "POWERED_BY" in RELATIONSHIP_KINDS
    assert "SHARES_REFERENCE_GROUND" in RELATIONSHIP_KINDS


def test_relationships_from_topology_and_parser():
    data, topology, ctx, _ = _load()
    store = EvidenceStore()
    relationships = build_relationships(topology, ctx, store)
    kinds = {r.kind for r in relationships}
    assert "POWERED_BY" in kinds
    assert "SHARES_REFERENCE_GROUND" in kinds
    assert "COMMUNICATES_WITH" in kinds
    for rel in relationships:
        assert rel.kind in RELATIONSHIP_KINDS
        assert rel.evidence_ids


def test_powered_by_uses_power_nets_only():
    data, topology, ctx, _ = _load()
    store = EvidenceStore()
    relationships = build_relationships(topology, ctx, store)
    power_nets = ctx.power_nets()
    for rel in relationships:
        if rel.kind == "POWERED_BY":
            assert rel.target in power_nets
