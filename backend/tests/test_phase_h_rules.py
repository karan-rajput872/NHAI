"""Phase H Gate 8 unit tests for the 7 new deterministic engineering validation rules."""

import uuid

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import ValidationContext
from app.validation.boq_rules import BOQDuplicateItemConsistencyRule
from app.validation.chainage_rules import ChainageProjectLengthConsistencyRule
from app.validation.cost_rules import BOQCostEstimateReconciliationRule
from app.validation.drainage_rules import DrainageInventoryConsistencyRule
from app.validation.geometry_rules import CrossSectionWidthCompositionRule
from app.validation.pavement_rules import PavementTotalThicknessArithmeticRule
from app.validation.registry import RuleRegistry
from app.validation.structure_rules import StructureMatchReconciliationRule


def _ent(
    *,
    doc_id: str = "doc-1",
    entity_type: str,
    entity_subtype: str,
    field_name: str,
    raw_value: str,
    normalized_value: str | None = None,
    unit: str | None = None,
    normalized_unit: str | None = None,
    confidence: float = 0.95,
    extraction_status: str = "extracted",
    extraction_method: str = "pymupdf",
    attributes: dict | None = None,
    page_number: int = 1,
) -> ExtractedEntityRecord:
    return ExtractedEntityRecord(
        id=str(uuid.uuid4()),
        document_id=doc_id,
        page_number=page_number,
        entity_type=entity_type,
        entity_subtype=entity_subtype,
        field_name=field_name,
        raw_value=raw_value,
        normalized_value=normalized_value,
        normalized_unit=normalized_unit,
        confidence=confidence,
        extraction_status=extraction_status,
        extraction_method=extraction_method,
        source_text=raw_value,
        attributes=attributes or {},
    )


def _ctx(doc_id: str = "doc-1", compared: list[str] | None = None) -> ValidationContext:
    return ValidationContext(
        primary_document_id=doc_id,
        compared_document_ids=compared or [doc_id],
    )


def test_val_ch_003_chainage_vs_project_length() -> None:
    rule = ChainageProjectLengthConsistencyRule()
    # Missing length -> NOT_EVALUATED
    ch = _ent(
        entity_type="chainage",
        entity_subtype="chainage_range",
        field_name="chainage_range",
        raw_value="0+000 to 10+000",
        normalized_value="0-10000",
        attributes={"start_m": 0, "end_m": 10000},
    )
    ne = rule.evaluate([ch], _ctx())
    assert ne[0].validation_status == "NOT_EVALUATED"

    # Matching length (10 km == 10000 m) -> PASS
    ln_ok = _ent(
        entity_type="project_metadata",
        entity_subtype="project_length",
        field_name="project_length",
        raw_value="10.0 km",
        normalized_value="10.0",
        unit="km",
        normalized_unit="km",
    )
    ok_res = rule.evaluate([ch, ln_ok], _ctx())
    assert ok_res[0].validation_status == "PASS"
    assert ok_res[0].source_references[1]["normalized_unit"] == "km"

    # Mismatch (12.5 km vs 10000 m) -> FAIL, and low-confidence OCR downgrades to REVIEW_REQUIRED
    ln_bad = _ent(
        entity_type="project_metadata",
        entity_subtype="project_length",
        field_name="project_length",
        raw_value="12.5 km",
        normalized_value="12.5",
        unit="km",
        normalized_unit="km",
        confidence=0.40,
        extraction_method="tesseract",
    )
    bad_res = rule.evaluate([ch, ln_bad], _ctx())
    assert bad_res[0].validation_status == "FAIL"

    reg = RuleRegistry([rule])
    downgraded = reg.run_all([ch, ln_bad], _ctx())
    assert downgraded[0].validation_status == "REVIEW_REQUIRED"


def test_val_geo_002_width_composition() -> None:
    rule = CrossSectionWidthCompositionRule()
    cw = _ent(
        entity_type="road_geometry",
        entity_subtype="dimension",
        field_name="carriageway_width",
        raw_value="14.0 m",
        normalized_value="14.0",
        unit="m",
        normalized_unit="metres",
    )
    lw = _ent(
        entity_type="road_geometry",
        entity_subtype="dimension",
        field_name="lane_width",
        raw_value="3.5 m",
        normalized_value="3.5",
        unit="m",
        normalized_unit="metres",
    )
    lanes = _ent(
        entity_type="road_geometry",
        entity_subtype="lane_configuration",
        field_name="number_of_lanes",
        raw_value="4 lanes",
        normalized_value="4",
        unit="lanes",
        normalized_unit="lanes",
    )
    assert rule.evaluate([cw, lw], _ctx())[0].validation_status == "NOT_EVALUATED"
    assert rule.evaluate([cw, lw, lanes], _ctx())[0].validation_status == "PASS"

    cw_bad = _ent(
        entity_type="road_geometry",
        entity_subtype="dimension",
        field_name="carriageway_width",
        raw_value="10.0 m",
        normalized_value="10.0",
        unit="m",
        normalized_unit="metres",
    )
    assert rule.evaluate([cw_bad, lw, lanes], _ctx())[0].validation_status == "FAIL"


def test_val_pav_002_total_thickness_arithmetic() -> None:
    rule = PavementTotalThicknessArithmeticRule()
    bc = _ent(
        entity_type="pavement_design",
        entity_subtype="pavement_layer",
        field_name="pavement_layer",
        raw_value="BC 40 mm",
        normalized_value="40",
        unit="mm",
        normalized_unit="mm",
        attributes={"layer_name": "BC"},
    )
    dbm = _ent(
        entity_type="pavement_design",
        entity_subtype="pavement_layer",
        field_name="pavement_layer",
        raw_value="DBM 100 mm",
        normalized_value="100",
        unit="mm",
        normalized_unit="mm",
        attributes={"layer_name": "DBM"},
    )
    tot_ok = _ent(
        entity_type="pavement_design",
        entity_subtype="pavement_layer",
        field_name="pavement_layer",
        raw_value="Total Thickness 140 mm",
        normalized_value="140",
        unit="mm",
        normalized_unit="mm",
        attributes={"layer_name": "TOTAL_THICKNESS"},
    )
    assert rule.evaluate([bc, dbm], _ctx())[0].validation_status == "NOT_EVALUATED"
    assert rule.evaluate([bc, dbm, tot_ok], _ctx())[0].validation_status == "PASS"

    tot_bad = _ent(
        entity_type="pavement_design",
        entity_subtype="pavement_layer",
        field_name="pavement_layer",
        raw_value="Total Thickness 200 mm",
        normalized_value="200",
        unit="mm",
        normalized_unit="mm",
        attributes={"layer_name": "TOTAL_THICKNESS"},
    )
    assert rule.evaluate([bc, dbm, tot_bad], _ctx())[0].validation_status == "FAIL"


def test_val_str_002_and_val_drn_001() -> None:
    str_rule = StructureMatchReconciliationRule()
    drn_rule = DrainageInventoryConsistencyRule()

    c1_d1 = _ent(
        doc_id="doc-1",
        entity_type="structure",
        entity_subtype="box_culvert",
        field_name="highway_structure",
        raw_value="Box Culvert BC-1 at Km 2+100",
        attributes={"identifier": "BC-1", "chainage_m": 2100},
    )
    c1_d2 = _ent(
        doc_id="doc-2",
        entity_type="structure",
        entity_subtype="box_culvert",
        field_name="highway_structure",
        raw_value="Box Culvert BC-1 at Km 2+100",
        attributes={"identifier": "BC-1", "chainage_m": 2100},
    )
    str_res = str_rule.evaluate([c1_d1, c1_d2], _ctx("doc-1", ["doc-1", "doc-2"]))
    assert str_res[0].validation_status == "PASS"
    assert str_res[0].attributes["match_classification"] == "CONFIDENT_MATCH"

    drn_res = drn_rule.evaluate([c1_d1, c1_d2], _ctx("doc-1", ["doc-1", "doc-2"]))
    assert drn_res[0].validation_status == "PASS"

    # Extra culvert in doc-2 -> FAIL
    c2_d2 = _ent(
        doc_id="doc-2",
        entity_type="structure",
        entity_subtype="pipe_culvert",
        field_name="highway_structure",
        raw_value="Pipe Culvert PC-2 at Km 4+500",
        attributes={"identifier": "PC-2", "chainage_m": 4500},
    )
    drn_fail = drn_rule.evaluate([c1_d1, c1_d2, c2_d2], _ctx("doc-1", ["doc-1", "doc-2"]))
    assert drn_fail[0].validation_status == "FAIL"

    # Unlabelled nearby culvert across docs -> REVIEW_REQUIRED (POSSIBLE_MATCH)
    u1 = _ent(
        doc_id="doc-1",
        entity_type="structure",
        entity_subtype="box_culvert",
        field_name="highway_structure",
        raw_value="Box Culvert at Km 5+000",
        attributes={"chainage_m": 5000},
    )
    u2 = _ent(
        doc_id="doc-2",
        entity_type="structure",
        entity_subtype="box_culvert",
        field_name="highway_structure",
        raw_value="Box Culvert at Km 5+020",
        attributes={"chainage_m": 5020},
    )
    str_poss = str_rule.evaluate([u1, u2], _ctx("doc-1", ["doc-1", "doc-2"]))
    assert str_poss[0].validation_status == "REVIEW_REQUIRED"
    assert str_poss[0].attributes["match_classification"] == "POSSIBLE_MATCH"


def test_val_boq_003_and_val_cost_002() -> None:
    boq_rule = BOQDuplicateItemConsistencyRule()
    cost_rule = BOQCostEstimateReconciliationRule()

    b1 = _ent(
        doc_id="doc-1",
        entity_type="boq_schedule",
        entity_subtype="boq_item",
        field_name="boq_item",
        raw_value="Item 1.01 Earthwork 100 cum @ 500 = 50000",
        normalized_value="50000",
        unit="inr",
        normalized_unit="inr",
        attributes={"item_number": "1.01", "item_unit": "cum", "rate": "500", "amount": "50000", "currency_unit": "inr"},
    )
    b1_dup_bad = _ent(
        doc_id="doc-2",
        entity_type="boq_schedule",
        entity_subtype="boq_item",
        field_name="boq_item",
        raw_value="Item 1.01 Earthwork 100 cum @ 650 = 65000",
        normalized_value="65000",
        unit="inr",
        normalized_unit="inr",
        attributes={"item_number": "1.01", "item_unit": "cum", "rate": "650", "amount": "65000", "currency_unit": "inr"},
    )
    assert boq_rule.evaluate([b1], _ctx())[0].validation_status == "NOT_EVALUATED"
    assert boq_rule.evaluate([b1, b1_dup_bad], _ctx("doc-1", ["doc-1", "doc-2"]))[0].validation_status == "FAIL"

    # Cost reconciliation: 50000 INR = 0.50 INR_lakh
    tot_ok = _ent(
        doc_id="doc-2",
        entity_type="cost_estimate",
        entity_subtype="grand_total",
        field_name="total_cost",
        raw_value="Total Cost: Rs. 0.50 Lakh",
        normalized_value="0.50",
        unit="inr_lakh",
        normalized_unit="inr_lakh",
    )
    assert cost_rule.evaluate([b1, tot_ok], _ctx("doc-1", ["doc-1", "doc-2"]))[0].validation_status == "PASS"

    tot_bad = _ent(
        doc_id="doc-2",
        entity_type="cost_estimate",
        entity_subtype="grand_total",
        field_name="total_cost",
        raw_value="Total Cost: Rs. 1.25 Lakh",
        normalized_value="1.25",
        normalized_unit="inr_lakh",
    )
    assert cost_rule.evaluate([b1, tot_bad], _ctx("doc-1", ["doc-1", "doc-2"]))[0].validation_status == "FAIL"


def test_phase_h_boundary_negative_mixed_unit_and_confidence_edge_cases() -> None:
    # 1. Confidence boundary: exactly 0.65 stays FAIL; 0.64 downgrades to REVIEW_REQUIRED
    ch_rule = ChainageProjectLengthConsistencyRule()
    ch = _ent(
        entity_type="chainage",
        entity_subtype="chainage_range",
        field_name="chainage_range",
        raw_value="0+000 to 10+000",
        normalized_value="0-10000",
        attributes={"start_m": 0, "end_m": 10000},
        confidence=0.95,
    )
    ln_at_threshold = _ent(
        entity_type="project_metadata",
        entity_subtype="project_length",
        field_name="project_length",
        raw_value="12.0 km",
        normalized_value="12.0",
        normalized_unit="km",
        confidence=0.65,
    )
    ln_below_threshold = _ent(
        entity_type="project_metadata",
        entity_subtype="project_length",
        field_name="project_length",
        raw_value="12.0 km",
        normalized_value="12.0",
        normalized_unit="km",
        confidence=0.64,
        extraction_method="tesseract",
    )
    reg = RuleRegistry([ch_rule])
    assert reg.run_all([ch, ln_at_threshold], _ctx())[0].validation_status == "FAIL"
    assert reg.run_all([ch, ln_below_threshold], _ctx())[0].validation_status == "REVIEW_REQUIRED"

    # 2. VAL-GEO-002: mixed units (cm vs m) PASS, and zero lane count -> REVIEW_REQUIRED
    geo_rule = CrossSectionWidthCompositionRule()
    cw_cm = _ent(
        entity_type="road_geometry",
        entity_subtype="dimension",
        field_name="carriageway_width",
        raw_value="700 cm",
        normalized_value="700",
        normalized_unit="cm",
    )
    lw_m = _ent(
        entity_type="road_geometry",
        entity_subtype="dimension",
        field_name="lane_width",
        raw_value="3.5 m",
        normalized_value="3.5",
        normalized_unit="metres",
    )
    lanes_2 = _ent(
        entity_type="road_geometry",
        entity_subtype="lane_configuration",
        field_name="number_of_lanes",
        raw_value="2 lanes",
        normalized_value="2",
        normalized_unit="lanes",
    )
    assert geo_rule.evaluate([cw_cm, lw_m, lanes_2], _ctx())[0].validation_status == "PASS"

    lanes_0 = _ent(
        entity_type="road_geometry",
        entity_subtype="lane_configuration",
        field_name="number_of_lanes",
        raw_value="0 lanes",
        normalized_value="0",
        normalized_unit="lanes",
    )
    assert geo_rule.evaluate([cw_cm, lw_m, lanes_0], _ctx())[0].validation_status == "REVIEW_REQUIRED"

    # 3. VAL-PAV-002: negative layer thickness -> REVIEW_REQUIRED
    pav_rule = PavementTotalThicknessArithmeticRule()
    bc_neg = _ent(
        entity_type="pavement_design",
        entity_subtype="pavement_layer",
        field_name="pavement_layer",
        raw_value="BC -40 mm",
        normalized_value="-40",
        normalized_unit="mm",
        attributes={"layer_name": "BC"},
    )
    dbm = _ent(
        entity_type="pavement_design",
        entity_subtype="pavement_layer",
        field_name="pavement_layer",
        raw_value="DBM 100 mm",
        normalized_value="100",
        normalized_unit="mm",
        attributes={"layer_name": "DBM"},
    )
    tot = _ent(
        entity_type="pavement_design",
        entity_subtype="pavement_layer",
        field_name="pavement_layer",
        raw_value="Total 60 mm",
        normalized_value="60",
        normalized_unit="mm",
        attributes={"layer_name": "TOTAL_THICKNESS"},
    )
    assert pav_rule.evaluate([bc_neg, dbm, tot], _ctx())[0].validation_status == "REVIEW_REQUIRED"

    # 4. VAL-BOQ-003: differing descriptions with same item_number -> REVIEW_REQUIRED (not FAIL)
    boq_rule = BOQDuplicateItemConsistencyRule()
    b_sched_a = _ent(
        doc_id="doc-1",
        entity_type="boq_schedule",
        entity_subtype="boq_item",
        field_name="boq_item",
        raw_value="1.01 Clearing",
        normalized_value="1000",
        normalized_unit="inr",
        attributes={
            "item_number": "1.01",
            "description": "Clearing and grubbing",
            "item_unit": "sqm",
            "rate": "50",
        },
    )
    b_sched_b = _ent(
        doc_id="doc-2",
        entity_type="boq_schedule",
        entity_subtype="boq_item",
        field_name="boq_item",
        raw_value="1.01 Excavation",
        normalized_value="2000",
        normalized_unit="inr",
        attributes={
            "item_number": "1.01",
            "description": "Earthwork excavation",
            "item_unit": "cum",
            "rate": "250",
        },
    )
    assert boq_rule.evaluate([b_sched_a, b_sched_b], _ctx("doc-1", ["doc-1", "doc-2"]))[0].validation_status == "REVIEW_REQUIRED"

    # 5. VAL-COST-002: negative BOQ amount -> REVIEW_REQUIRED
    cost_rule = BOQCostEstimateReconciliationRule()
    b_neg = _ent(
        doc_id="doc-1",
        entity_type="boq_schedule",
        entity_subtype="boq_item",
        field_name="boq_item",
        raw_value="-500",
        normalized_value="-500",
        normalized_unit="inr",
        attributes={"amount": "-500", "currency_unit": "inr"},
    )
    tot_c = _ent(
        doc_id="doc-2",
        entity_type="cost_estimate",
        entity_subtype="grand_total",
        field_name="total_cost",
        raw_value="Total Cost: Rs. 1.25 Lakh",
        normalized_value="1.25",
        normalized_unit="inr_lakh",
    )
    assert cost_rule.evaluate([b_neg, tot_c], _ctx("doc-1", ["doc-1", "doc-2"]))[0].validation_status == "REVIEW_REQUIRED"
