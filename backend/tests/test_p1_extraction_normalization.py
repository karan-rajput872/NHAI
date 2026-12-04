"""P1 engineering data extraction and unit normalization regression tests."""

from decimal import Decimal
import uuid

from app.extraction.normalizers import (
    convert_cost_unit,
    normalize_chainage,
    normalize_chainage_with_notation,
    normalize_compound_dimension,
    normalize_cost_to_lakh,
)
from app.extraction.text_extractor import extract_entities_from_page_text
from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import ValidationContext
from app.validation.cost_rules import CostEstimateConsistencyRule


def _make_entity(
    *,
    doc_id: str,
    entity_type: str,
    entity_subtype: str,
    field_name: str,
    raw_value: str,
    normalized_value: str | None,
    normalized_unit: str | None,
    page_number: int = 1,
    source_text: str = "",
) -> ExtractedEntityRecord:
    return ExtractedEntityRecord(
        id=str(uuid.uuid4()),
        document_id=doc_id,
        entity_type=entity_type,
        entity_subtype=entity_subtype,
        field_name=field_name,
        raw_value=raw_value,
        normalized_value=normalized_value,
        normalized_unit=normalized_unit,
        attributes=None,
        page_number=page_number,
        source_table_id=None,
        source_row_index=None,
        source_text=source_text or raw_value,
        extraction_method="regex_labeled_text",
        confidence=0.9,
        extraction_status="extracted" if normalized_value else "ambiguous",
    )


def test_compound_dimensions_positive_and_negative() -> None:
    """Compound geometry patterns extract total width while preserving source text and rejecting invalid expressions."""
    text = (
        "Carriageway Width: 2 x 7.0 m\n"
        "Median Width: 2 × 2.5 m\n"
        "Shoulder Width: 2 Nos. x 1.5 m\n"
        "Traffic Count: 2 x 500\n"
    )
    entities = extract_entities_from_page_text(page_number=3, text=text)
    geo = {e.field_name: e for e in entities if e.entity_type == "road_geometry"}

    assert geo["carriageway_width"].normalized_value == "14"
    assert geo["carriageway_width"].normalized_unit == "metres"
    assert geo["carriageway_width"].raw_value == "2 x 7.0 m"
    assert geo["carriageway_width"].page_number == 3
    assert geo["carriageway_width"].attributes["count"] == "2"
    assert geo["carriageway_width"].attributes["unit_dimension"] == "7"

    assert geo["median_width"].normalized_value == "5"
    assert geo["median_width"].raw_value == "2 × 2.5 m"

    assert geo["shoulder_width"].normalized_value == "3"
    assert geo["shoulder_width"].raw_value == "2 Nos. x 1.5 m"

    # Non-dimension multiplication without geometry label/unit is not extracted as road_geometry
    assert "traffic_count" not in geo

    # Negative: zero count or missing unit is marked ambiguous
    _, _, status, _ = normalize_compound_dimension("0", "7.0", "m")
    assert status == "ambiguous"
    _, _, status_no_unit, _ = normalize_compound_dimension("2", "7.0", None)
    assert status_no_unit == "ambiguous"


def test_chainage_decimal_km_and_km_plus_m_and_invalid() -> None:
    """Decimal Km and Km+m notations normalize accurately while invalid/ambiguous formats are rejected."""
    assert normalize_chainage_with_notation("KM 12+500") == (12500, "metres", "km_plus_m")
    assert normalize_chainage_with_notation("12+500") == (12500, "metres", "km_plus_m")
    assert normalize_chainage_with_notation("Km 12.5") == (12500, "metres", "decimal_km")

    # Invalid or unlabelled decimals must not guess chainage
    assert normalize_chainage("12+50") is None
    assert normalize_chainage("12+1500") is None
    assert normalize_chainage("12.5") is None

    text = (
        "Project stretch: Km 0.0 to Km 12.5\n"
        "Culvert location at KM 12+500 and Ch. 14.250\n"
        "Random number 12.5 without prefix\n"
    )
    entities = extract_entities_from_page_text(page_number=2, text=text)
    ranges = [e for e in entities if e.entity_type == "chainage" and e.entity_subtype == "chainage_range"]
    points = [e for e in entities if e.entity_type == "chainage" and e.entity_subtype == "chainage_point"]

    assert len(ranges) == 1
    assert ranges[0].normalized_value == "0-12500"
    assert ranges[0].attributes["start_notation"] == "decimal_km"
    assert ranges[0].attributes["end_notation"] == "decimal_km"
    assert ranges[0].page_number == 2

    point_vals = {p.raw_value: (p.normalized_value, (p.attributes or {}).get("notation")) for p in points}
    assert point_vals["KM 12+500"] == ("12500", "km_plus_m")
    assert point_vals["Ch. 14.250"] == ("14250", "decimal_km")
    assert "12.5" not in point_vals


def test_cost_unit_normalization_and_validation_equivalence_and_conflict() -> None:
    """INR crore and INR lakh convert deterministically (1 crore = 100 lakh) without hiding real differences."""
    assert normalize_cost_to_lakh("2", "INR_crore") == Decimal("200")
    assert normalize_cost_to_lakh("200", "INR_lakh") == Decimal("200")
    assert convert_cost_unit("150", "INR_lakh", "INR_crore") == Decimal("1.50")
    assert normalize_cost_to_lakh("100", "USD") is None
    assert normalize_cost_to_lakh(None, "INR_lakh") is None

    rule = CostEstimateConsistencyRule()
    ctx = ValidationContext(primary_document_id="doc-a", compared_document_ids=["doc-a", "doc-b"])

    # 1. Equivalent across documents: INR 2 crore vs INR 200 lakh -> PASS
    e_crore = _make_entity(
        doc_id="doc-a",
        entity_type="cost_estimate",
        entity_subtype="component_cost",
        field_name="construction_cost",
        raw_value="Rs. 2 Crore",
        normalized_value="2",
        normalized_unit="INR_crore",
        page_number=1,
    )
    e_lakh = _make_entity(
        doc_id="doc-b",
        entity_type="cost_estimate",
        entity_subtype="component_cost",
        field_name="construction_cost",
        raw_value="Rs. 200 Lakh",
        normalized_value="200",
        normalized_unit="INR_lakh",
        page_number=4,
    )
    findings_eq = rule.evaluate([e_crore, e_lakh], ctx)
    assert len(findings_eq) == 1
    assert findings_eq[0].validation_status == "PASS"
    assert findings_eq[0].difference == "0 INR_lakh"
    assert findings_eq[0].source_references[0]["raw_value"] == "Rs. 2 Crore"
    assert findings_eq[0].source_references[1]["raw_value"] == "Rs. 200 Lakh"

    # 2. Genuinely different: INR 2 crore vs INR 250 lakh -> FAIL with 50 INR_lakh difference
    e_lakh_diff = _make_entity(
        doc_id="doc-b",
        entity_type="cost_estimate",
        entity_subtype="component_cost",
        field_name="construction_cost",
        raw_value="Rs. 250 Lakh",
        normalized_value="250",
        normalized_unit="INR_lakh",
        page_number=4,
    )
    findings_diff = rule.evaluate([e_crore, e_lakh_diff], ctx)
    assert len(findings_diff) == 1
    assert findings_diff[0].validation_status == "FAIL"
    assert findings_diff[0].expected_value == "200 INR_lakh"
    assert findings_diff[0].observed_value == "250 INR_lakh"
    assert findings_diff[0].difference == "50 INR_lakh"

    # 3. Cross-scale grand total: 150 Lakh + 50 Lakh = 2.00 Crore -> PASS
    c1 = _make_entity(
        doc_id="doc-a",
        entity_type="cost_estimate",
        entity_subtype="component_cost",
        field_name="civil_cost",
        raw_value="Rs. 150 Lakh",
        normalized_value="150",
        normalized_unit="INR_lakh",
    )
    c2 = _make_entity(
        doc_id="doc-a",
        entity_type="cost_estimate",
        entity_subtype="component_cost",
        field_name="la_cost",
        raw_value="Rs. 50 Lakh",
        normalized_value="50",
        normalized_unit="INR_lakh",
    )
    gt = _make_entity(
        doc_id="doc-a",
        entity_type="cost_estimate",
        entity_subtype="grand_total",
        field_name="grand_total_cost",
        raw_value="Rs. 2.00 Crore",
        normalized_value="2.00",
        normalized_unit="INR_crore",
    )
    findings_sum = rule.evaluate([c1, c2, gt], ctx)
    assert len(findings_sum) == 1
    assert findings_sum[0].validation_status == "PASS"

    # 4. Unsupported/ambiguous unit -> REVIEW_REQUIRED (never automatic PASS)
    e_ambig = _make_entity(
        doc_id="doc-b",
        entity_type="cost_estimate",
        entity_subtype="component_cost",
        field_name="construction_cost",
        raw_value="200",
        normalized_value="200",
        normalized_unit="USD",
    )
    findings_ambig = rule.evaluate([e_crore, e_ambig], ctx)
    assert findings_ambig[0].validation_status == "REVIEW_REQUIRED"
