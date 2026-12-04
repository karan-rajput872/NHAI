# Phase H — Implementation Plan
## Engineering Validation Expansion, Cross-Document Intelligence, Evidence Traceability & Confidence-Aware Evaluation

**Date:** 2026-12-04  
**Baseline:** Phases A–G complete (`115 passed, 2 skipped, 0 failed, 1 warning`; Alembic head `0006_phase_g_storage_audit`)

---

## 1. Current Architecture Inventory (Gate 1 Audit)

- **Core Framework (`backend/app/validation/`):**
  - `base.py`: `ValidationRule` ABC, `ValidationContext`, `ValidationFindingCandidate`, `build_source_reference()`, `build_source_snapshot()`, `build_evaluation_trace()`, `make_not_evaluated()`.
  - `registry.py`: `RuleRegistry.run_all()` with `is_active` check, `applicable_document_types` applicability gate, mandatory `StandardSourceRecord` verification gate (`SOURCE_UNVERIFIED` -> `NOT_EVALUATED`), `assess_finding_confidence()` downgrade policy, per-rule exception isolation (`ERROR` status), and `evaluation_trace` attachment.
  - `confidence_policy.py`: `assess_finding_confidence()` (`min_confidence=0.65`, `UNCERTAIN_STATUSES = {"ambiguous", "partial", "needs_ocr", "error"}`).
  - `comparison.py`: `parse_float()`, `convert_to_canonical_unit()`, `extract_structure_identifier()`, `group_structures_by_identity()`.
  - `validation_service.py`: `build_default_registry()`, `run_document_validation()`, `list_validation_results()`, `get_validation_summary()`, `get_validation_result()`.
- **Existing 9 Rules:**
  1. `VAL-CH-001` (`ChainageRangeConsistencyRule`, `1.0.0`, `road_geometry` / `chainage`, `CONSISTENCY`)
  2. `VAL-CH-002` (`StructureChainageConsistencyRule`, `1.0.0`, `road_geometry` / `chainage`, `CONSISTENCY`)
  3. `VAL-GEO-001` (`RoadGeometryConsistencyRule`, `1.0.0`, `road_geometry` / `geometry`, `CONSISTENCY`)
  4. `VAL-PAV-001` (`PavementThicknessConsistencyRule`, `1.0.0`, `pavement_engineering` / `pavement`, `CONSISTENCY`)
  5. `VAL-STR-001` (`StructureDimensionConsistencyRule`, `1.0.0`, `structures_geotechnical` / `structure`, `CONSISTENCY`)
  6. `VAL-BOQ-001` (`BOQConsistencyRule`, `1.0.0`, `cost_boq_compliance` / `boq`, `COMPLETENESS`)
  7. `VAL-BOQ-002` (`BOQArithmeticRule`, `1.0.0`, `cost_boq_compliance` / `boq`, `ARITHMETIC`)
  8. `VAL-COST-001` (`CostEstimateConsistencyRule`, `1.0.0`, `cost_boq_compliance` / `cost`, `CONSISTENCY`)
  9. `VAL-REQ-001` (`ExplicitEngineeringRequirementRule`, `1.0.0`, `engineering_requirement` / `engineering_requirement`, `ENGINEERING_REQUIREMENT`)

---

## 2. Confirmed Gaps

1. **Cross-domain & arithmetic gaps within existing extracted data:**
   - Chainage span (`end_m - start_m`) is not reconciled against extracted `project_length`.
   - Road geometry does not check width composition (`carriageway_width` vs `number_of_lanes * lane_width`).
   - Pavement validation does not sum individual layer thicknesses against `total_thickness` / `total_crust`.
   - BOQ validation does not detect duplicate/conflicting BOQ item numbers across schedules/documents, nor reconcile the sum of BOQ item amounts against `cost_estimate` `total_cost`.
   - Drainage/culvert inventory consistency is not separated or tracked in its own domain/category.
2. **Cross-document entity matching & ambiguity handling:**
   - `comparison.py` lacks an explicit `MatchConfidence` enum (`CONFIDENT_MATCH`, `POSSIBLE_MATCH`, `AMBIGUOUS_MATCH`, `NO_MATCH`) and structured multi-document evidence comparison helper preserving original + normalized values, document ID, page, extraction method, and confidence.
3. **API visibility gaps:**
   - No endpoint to retrieve the registered rule catalogue and metadata (`GET /api/v1/validation/rules`).
   - No project-level aggregated validation summary or review-required findings endpoints (`GET /api/v1/projects/{project_id}/validations/summary`, `GET /api/v1/projects/{project_id}/validations/review-required`).

---

## 3. Proposed Implementation

### 3.1 Cross-Document Matching & Evidence Traceability (`comparison.py`, `base.py`)
- Add `MatchClassification` enum (`CONFIDENT_MATCH`, `POSSIBLE_MATCH`, `AMBIGUOUS_MATCH`, `NO_MATCH`).
- Add `build_evidence_record(entity)` and `match_structure_entities()` (distinguishing confident ID match, possible/ambiguous nearby-chainage same-subtype match -> `REVIEW_REQUIRED`, and no match).
- Preserve `original_value`, `normalized_value`, `original_unit`, `normalized_unit`, `document_id`, `page_number`, `entity_id`, `extraction_method`, and `confidence` in `source_references` / `evaluation_trace`.

### 3.2 New Rule Catalogue (7 Deterministic Rules, No Invented Standards)
1. `VAL-CH-003` — Chainage Span vs Project Length Consistency (`road_geometry` / `chainage`, `1.0.0`)
2. `VAL-GEO-002` — Cross-Section Width Composition Consistency (`road_geometry` / `geometry`, `1.0.0`)
3. `VAL-PAV-002` — Pavement Total Thickness Arithmetic Consistency (`pavement_engineering` / `pavement`, `1.0.0`)
4. `VAL-STR-002` — Structure Schedule & Ambiguous Match Reconciliation (`structures_geotechnical` / `structure`, `1.0.0`)
5. `VAL-DRN-001` — Drainage & Culvert Inventory Consistency (`drainage_hydraulics` / `drainage`, `1.0.0`)
6. `VAL-BOQ-003` — BOQ Duplicate Item & Unit-Rate Consistency (`cost_boq_compliance` / `boq`, `1.0.0`)
7. `VAL-COST-002` — BOQ Sum vs Cost Estimate Total Consistency (`cost_boq_compliance` / `cost`, `1.0.0`)

### 3.3 Database & Migration Requirements
- **No schema migration required.** `ValidationResultRecord` (`validation_results` table) already persists `rule_id`, `rule_name`, `validation_category` (`String(48)`), `validation_status`, `summary`, `explanation`, `expected_value`, `observed_value`, `difference`, `tolerance`, `source_entity_ids` (JSON), `source_references` (JSON), `rule_version`, `evaluated_at`, and `attributes` (JSON). Existing `0001`–`0006` migrations and historical validation records remain untouched and readable.

### 3.4 API Additions (Backward-Compatible, Phase F Authorized)
- Add `DRAINAGE = "drainage"` to `ValidationCategory` enum in `app/schemas/validation.py`.
- Add `GET /api/v1/validation/rules` (authenticated) returning the active rule catalogue metadata.
- Add `GET /api/v1/projects/{project_id}/validations/summary` and `GET /api/v1/projects/{project_id}/validations/review-required` (enforcing `require_project_access`) to inspect project-wide validation summaries and review-required findings across project documents.

### 3.5 Deferred Rules & External Dependencies
- **Deferred (no authoritative verified standard / missing extraction inputs):** IRC horizontal/vertical curve & sight-distance checks, IRC:37/58 pavement crust vs CBR/MSA adequacy, hydrological design discharge & return-period adequacy, and regional SOR unit-rate benchmarking.
- **External prerequisites:** Live PostgreSQL (`TEST_POSTGRES_URL`) and Tesseract OCR (`tesseract.exe`).

---

## 4. Test Strategy & Acceptance Criteria
- Unit tests for all 7 new rules covering valid/invalid/boundary/missing/null/unit-mismatch/low-confidence/inapplicable cases.
- Cross-document matching tests (`CONFIDENT_MATCH`, `POSSIBLE_MATCH`, `AMBIGUOUS_MATCH`, `NO_MATCH`), conflicting evidence preservation, and project isolation.
- API & RBAC tests for new endpoints (`401`, `403`, `200`, `404`).
- Full backend regression reconciliation against the Phase G baseline (`115 passed, 2 skipped, 0 failed, 1 warning`).
