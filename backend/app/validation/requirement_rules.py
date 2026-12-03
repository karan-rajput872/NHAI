"""Explicit engineering standard requirement validation (never invents IRC/MoRTH clauses)."""

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_source_reference,
    make_not_evaluated,
)
from app.validation.comparison import convert_to_canonical_unit


class ExplicitEngineeringRequirementRule(ValidationRule):
    """Evaluate only caller-provided explicit standard requirements with full clause citations."""

    rule_id = "VAL-REQ-001"
    rule_name = "Explicit Engineering Standard Requirement Check"
    description = "Evaluates explicitly supplied engineering standard clauses without inventing IRC/MoRTH thresholds."
    category = "engineering_requirement"
    applicable_entity_types = (
        "road_geometry",
        "pavement_design",
        "traffic_survey",
        "project_metadata",
    )
    required_fields = ()

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        if not context.explicit_requirements:
            return [
                make_not_evaluated(
                    self,
                    "No explicit engineering standard requirements were supplied; no IRC/MoRTH thresholds are hardcoded.",
                )
            ]

        findings: list[ValidationFindingCandidate] = []
        for req in context.explicit_requirements:
            std_meta = {
                "standard_name": req.standard_name,
                "clause_reference": req.clause_reference,
                "version_or_year": req.version_or_year,
                "requirement_summary": req.requirement_summary,
            }
            if not req.standard_name.strip() or not req.clause_reference.strip():
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="NOT_EVALUATED",
                        summary="Requirement skipped: missing standard name or clause reference.",
                        explanation="Engineering requirement checks require an explicit standard_name and clause_reference.",
                        rule_version=self.rule_version,
                        attributes=std_meta,
                    )
                )
                continue

            matching = [e for e in entities if e.field_name == req.target_field]
            if not matching:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="NOT_EVALUATED",
                        summary=f"{req.standard_name} ({req.clause_reference}): input '{req.target_field}' not found.",
                        explanation=f"Required extracted field '{req.target_field}' is unavailable.",
                        expected_value=f"min={req.min_value}, max={req.max_value} {req.expected_unit}",
                        rule_version=self.rule_version,
                        attributes=std_meta,
                    )
                )
                continue

            expected_canon = convert_to_canonical_unit("1", req.expected_unit)
            if expected_canon is None:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Unsupported expected unit '{req.expected_unit}' for '{req.target_field}'.",
                        explanation="Cannot convert unit for standard requirement comparison.",
                        source_entity_ids=[e.id for e in matching],
                        source_references=[build_source_reference(e) for e in matching],
                        rule_version=self.rule_version,
                        attributes=std_meta,
                    )
                )
                continue

            factor_to_canon, canon_unit = expected_canon
            min_canon = req.min_value * factor_to_canon if req.min_value is not None else None
            max_canon = req.max_value * factor_to_canon if req.max_value is not None else None

            for ent in matching:
                obs_conv = convert_to_canonical_unit(ent.normalized_value, ent.normalized_unit)
                if obs_conv is None or obs_conv[1] != canon_unit:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="REVIEW_REQUIRED",
                            summary=f"{req.standard_name} ({req.clause_reference}): incompatible unit for '{req.target_field}'.",
                            explanation="Extracted unit cannot be converted to the requirement's canonical unit.",
                            observed_value=ent.raw_value,
                            source_entity_ids=[ent.id],
                            source_references=[build_source_reference(ent)],
                            rule_version=self.rule_version,
                            attributes=std_meta,
                        )
                    )
                    continue

                obs_val = obs_conv[0]
                passed = True
                if min_canon is not None and obs_val < min_canon:
                    passed = False
                if max_canon is not None and obs_val > max_canon:
                    passed = False

                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS" if passed else "FAIL",
                        summary=(
                            f"{req.standard_name} ({req.clause_reference}): '{req.target_field}' "
                            f"{'meets' if passed else 'violates'} explicit requirement."
                        ),
                        explanation=req.requirement_summary,
                        expected_value=f"min={req.min_value}, max={req.max_value} {req.expected_unit}",
                        observed_value=ent.raw_value,
                        source_entity_ids=[ent.id],
                        source_references=[build_source_reference(ent)],
                        rule_version=self.rule_version,
                        attributes=std_meta,
                    )
                )

        return findings
