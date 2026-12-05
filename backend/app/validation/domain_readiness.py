"""Structured engineering domain compliance readiness assessment (no invented thresholds)."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.extracted_entity import ExtractedEntityRecord
from app.models.standard_source import StandardSourceRecord
from app.schemas.standards import SourceVerificationStatus


def compute_domain_readiness(
    db: Session,
    document_id: str | None = None,
) -> list[dict]:
    """Assess readiness across the 6 engineering domains based on real inputs and verified sources."""
    verified_sources_count = (
        db.execute(
            select(func.count())
            .select_from(StandardSourceRecord)
            .where(StandardSourceRecord.verification_status == SourceVerificationStatus.VERIFIED.value)
        ).scalar_one()
        or 0
    )

    present_entity_types: set[str] = set()
    if document_id:
        rows = db.execute(
            select(ExtractedEntityRecord.entity_type)
            .where(ExtractedEntityRecord.document_id == document_id)
            .distinct()
        ).all()
        present_entity_types = {r[0] for r in rows}

    domains = [
        {
            "domain": "road_geometry",
            "readiness_status": "SOURCE_REQUIRED" if verified_sources_count == 0 else "IMPLEMENTABLE_NOW",
            "available_entity_types": [t for t in ("road_geometry", "chainage") if not document_id or t in present_entity_types],
            "missing_entity_types": ["horizontal_curve", "vertical_gradient", "sight_distance", "superelevation"],
            "verified_sources_count": verified_sources_count,
            "existing_consistency_rules": ["VAL-GEO-001", "VAL-GEO-002", "VAL-CH-001", "VAL-CH-003"],
            "blocked_authoritative_checks": ["IRC geometric standards (sight distance, superelevation, gradient)"],
            "recommended_next_step": "Register and verify authoritative IRC geometric standard clauses before enabling compliance checks.",
        },
        {
            "domain": "pavement_engineering",
            "readiness_status": "SOURCE_REQUIRED" if verified_sources_count == 0 else "IMPLEMENTABLE_NOW",
            "available_entity_types": [t for t in ("pavement_design", "traffic_survey") if not document_id or t in present_entity_types],
            "missing_entity_types": ["pavement_material_grade", "design_life_years"],
            "verified_sources_count": verified_sources_count,
            "existing_consistency_rules": ["VAL-PAV-001", "VAL-PAV-002"],
            "blocked_authoritative_checks": ["IRC:37 / IRC:58 pavement crust adequacy vs MSA and CBR"],
            "recommended_next_step": "Register verified IRC pavement design tables and extract material grades.",
        },
        {
            "domain": "traffic_engineering",
            "readiness_status": "EXTRACTION_REQUIRED",
            "available_entity_types": [t for t in ("traffic_survey",) if not document_id or t in present_entity_types],
            "missing_entity_types": ["traffic_growth_rate", "vehicle_damage_factor", "axle_load_spectrum"],
            "verified_sources_count": verified_sources_count,
            "existing_consistency_rules": [],
            "blocked_authoritative_checks": ["MSA projection and lane-capacity compliance"],
            "recommended_next_step": "Extract traffic growth rate and axle-load parameters and register verified IRC traffic standards.",
        },
        {
            "domain": "drainage_hydraulics",
            "readiness_status": "HUMAN_REVIEW_REQUIRED",
            "available_entity_types": [t for t in ("structure",) if not document_id or t in present_entity_types],
            "missing_entity_types": ["catchment_area", "design_discharge_cumecs", "high_flood_level"],
            "verified_sources_count": verified_sources_count,
            "existing_consistency_rules": ["VAL-CH-002", "VAL-STR-001", "VAL-DRN-001"],
            "blocked_authoritative_checks": ["Hydraulic waterway & culvert discharge adequacy"],
            "recommended_next_step": "Requires hydrological inputs and qualified drainage engineering review.",
        },
        {
            "domain": "structures_geotechnical",
            "readiness_status": "HUMAN_REVIEW_REQUIRED",
            "available_entity_types": [t for t in ("structure",) if not document_id or t in present_entity_types],
            "missing_entity_types": ["safe_bearing_capacity", "foundation_type", "scour_depth"],
            "verified_sources_count": verified_sources_count,
            "existing_consistency_rules": ["VAL-STR-001", "VAL-STR-002", "VAL-CH-002"],
            "blocked_authoritative_checks": ["Bridge foundation & geotechnical compliance"],
            "recommended_next_step": "Requires geotechnical borelog extraction and structural engineer sign-off.",
        },
        {
            "domain": "cost_boq_compliance",
            "readiness_status": "SOURCE_REQUIRED" if verified_sources_count == 0 else "IMPLEMENTABLE_NOW",
            "available_entity_types": [t for t in ("boq_schedule", "cost_estimate") if not document_id or t in present_entity_types],
            "missing_entity_types": ["sor_schedule_reference", "sor_revision_year"],
            "verified_sources_count": verified_sources_count,
            "existing_consistency_rules": ["VAL-BOQ-001", "VAL-BOQ-002", "VAL-BOQ-003", "VAL-COST-001", "VAL-COST-002"],
            "blocked_authoritative_checks": ["Schedule of Rates (SOR) unit-rate benchmarking"],
            "recommended_next_step": "Register regional SOR schedule/revision before unit-rate compliance checks.",
        },
    ]
    return domains
