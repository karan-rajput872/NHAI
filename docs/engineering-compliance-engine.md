# DPR Intelligence — Engineering Compliance Engine

## 1. Architecture
Extends Stage 4 (`backend/app/validation/`) cleanly without breaking the 9 existing rules (`VAL-CH-001`..`VAL-REQ-001`):
- `ValidationRule` (`base.py`): Declarative `domain`, `rule_kind` (`CONSISTENCY`, `COMPLETENESS`, `ARITHMETIC`, `ENGINEERING_REQUIREMENT`, `STANDARDS_COMPLIANCE`), `required_source_ids`, `applicable_document_types`, `is_active`.
- `RuleRegistry.run_all()` (`registry.py`): Enforces applicability checks, mandatory source-verification gate (`STANDARDS_COMPLIANCE` or `required_source_ids` -> `NOT_EVALUATED` with `evaluation_reason="SOURCE_UNVERIFIED"` when missing/unverified), exception isolation (`ERROR`), and structured `evaluation_trace` attachment.
- `VAL-REQ-001` (`requirement_rules.py`): Integrates with `standards_sources` via optional `ExplicitRequirementInput.source_id`, preserving backward compatibility for legacy caller-supplied citations while labeling them `CALLER_SUPPLIED_UNVERIFIED`.
- `ValidationResultRecord.project_id`: Persisted with additive migration in `init_db()`.

## 2. AI Boundary
Deterministic code is the sole authority for `PASS`, `FAIL`, `REVIEW_REQUIRED`, `NOT_EVALUATED`, and `ERROR`. AI must never invent standards/thresholds or override verification gates.

## 3. Domain Readiness (`GET /api/v1/standards/readiness`)
Assesses `road_geometry`, `pavement_engineering`, `traffic_engineering`, `drainage_hydraulics`, `structures_geotechnical`, and `cost_boq_compliance` as `IMPLEMENTABLE_NOW`, `SOURCE_REQUIRED`, `EXTRACTION_REQUIRED`, or `HUMAN_REVIEW_REQUIRED`.
