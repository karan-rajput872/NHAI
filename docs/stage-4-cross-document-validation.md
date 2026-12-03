# Stage 4: Cross-Document Consistency & Engineering Validation

**Project:** DPR Intelligence — NHAI Innovation Hackathon 8.0  
**Scope:** Deterministic rule-based consistency and explicit engineering validation over persisted Stage 3 `extracted_entities`. *(Stage 5 severity/evidence/report exports are not implemented here.)*

---

## 1. Validation Architecture
Located in `backend/app/validation/`:
- `base.py`: `ValidationRule` ABC, `ValidationContext`, `ValidationFindingCandidate`, `build_source_reference`, `make_not_evaluated`.
- `comparison.py`: Unit conversion (`convert_to_canonical_unit`) and conservative structure identity grouping (`group_structures_by_identity`).
- `registry.py`: `RuleRegistry` executing rules with per-rule exception isolation (`ERROR` status on unexpected failures).
- Domain rule modules: `chainage_rules.py`, `geometry_rules.py`, `pavement_rules.py`, `structure_rules.py`, `boq_rules.py`, `cost_rules.py`, `requirement_rules.py`.
- `validation_service.py`: Transaction-safe orchestration, cross-document explicit scoping, pagination, and summary queries.

## 2. Data Model (`validation_results`)
[ValidationResultRecord](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/models/validation_result.py) stores:
`id`, `document_id` (FK → `documents.id` `ON DELETE CASCADE`), `rule_id`, `rule_name`, `validation_category`, `validation_status`, `summary`, `explanation`, `expected_value`, `observed_value`, `difference`, `tolerance`, `source_entity_ids` (JSON), `source_references` (JSON), `rule_version`, `evaluated_at`, `attributes` (JSON).

## 3. Rule Registry
1. `VAL-CH-001`: Chainage Range Order & Consistency (`chainage`)
2. `VAL-CH-002`: Structure Chainage Consistency (`chainage`)
3. `VAL-GEO-001`: Road Geometry Parameter Consistency (`geometry`)
4. `VAL-PAV-001`: Pavement Layer Thickness Consistency (`pavement`)
5. `VAL-STR-001`: Structure Dimension Consistency (`structure`)
6. `VAL-BOQ-001`: BOQ Completeness, Units & Duplicate Reference Check (`boq`)
7. `VAL-BOQ-002`: BOQ Quantity × Rate Arithmetic Check (`boq`, `ROUND_HALF_UP` 2dp)
8. `VAL-COST-001`: Cost Estimate Component & Total Consistency (`cost`)
9. `VAL-REQ-001`: Explicit Engineering Standard Requirement Check (`engineering_requirement`)

## 4. Matching Methodology
Conservative matching only:
- Structures match only on `(entity_subtype, explicit_identifier)`. Unlabelled structures are never auto-merged; multiple unlabelled occurrences with differing chainages return `REVIEW_REQUIRED`.
- Cross-document comparisons occur **only** across `related_document_ids` explicitly passed in `ValidationRunRequest`; unrelated uploaded documents are never mixed automatically.

## 5. Status Definitions
- `PASS`: Rule evaluated and condition satisfied.
- `FAIL`: Rule evaluated and deterministic discrepancy/violation detected.
- `REVIEW_REQUIRED`: Ambiguous units, unlabelled multi-occurrence entities, or missing partial inputs.
- `NOT_EVALUATED`: Required extracted inputs or explicit standard clauses are absent.
- `ERROR`: Rule raised an unexpected runtime exception.

## 6. Provenance Strategy
Every result stores `rule_id`, `rule_version`, `source_entity_ids`, and `source_references` (`entity_id`, `document_id`, `page_number`, `source_table_id`, `source_row_index`, `field_name`, `raw_value`, `normalized_value`, `normalized_unit`, `source_text`).

## 7. API Documentation (For Frontend Integration)

- `POST /api/v1/documents/{document_id}/validate` (optional JSON body `{"related_document_ids": [...], "explicit_requirements": [...]}`)
  ```json
  {
    "document_id": "11111111-1111-1111-1111-111111111111",
    "original_filename": "vol1.pdf",
    "compared_document_ids": ["11111111-...", "22222222-..."],
    "total_rules_executed": 9,
    "total_results_generated": 9,
    "counts_by_status": {"FAIL": 1, "NOT_EVALUATED": 8},
    "counts_by_category": {"pavement": 1, "chainage": 2, "geometry": 1, "boq": 2, "cost": 1, "engineering_requirement": 1, "structure": 1},
    "evaluated_at": "2026-12-03T10:40:00Z"
  }
  ```
- `GET /api/v1/documents/{document_id}/validations?page=1&page_size=25&validation_category=pavement&validation_status=FAIL&rule_id=VAL-PAV-001`
- `GET /api/v1/documents/{document_id}/validations/summary`
- `GET /api/v1/documents/{document_id}/validations/{validation_id}`

## 8. Known Limitations & Compliance Boundary
- **Internal Consistency vs. IRC/MoRTH Compliance:** Passing internal consistency checks does **not** certify IRC/MoRTH engineering compliance. `VAL-REQ-001` evaluates only caller-supplied explicit clauses and returns `NOT_EVALUATED` otherwise.
- No hardcoded IRC/MoRTH thresholds are invented.

## 9. Example Outcomes
- **PASS:** `VAL-GEO-001` — `1.5 m` and `1500 mm` both normalize to `1.5 metres` (`difference: "0 metres"`).
- **FAIL:** `VAL-PAV-001` — `DBM 50 mm` vs `DBM 75 mm` (`difference: "25 mm"`), retaining both source references.
- **REVIEW_REQUIRED:** `VAL-CH-002` — Multiple unlabelled culverts at different chainages.
- **NOT_EVALUATED:** `VAL-REQ-001` — No explicit standard requirements provided.
