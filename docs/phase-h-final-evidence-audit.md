# Phase H — Final Acceptance Evidence Audit

**Audit Mode:** Strictly read-only, source- and test-evidence-based verification  
**Verdict:** **PHASE H FINAL AUDIT ACCEPTED WITH DOCUMENTED LIMITATIONS**

---

## 1. Executive Verdict

**PHASE H FINAL AUDIT ACCEPTED WITH DOCUMENTED LIMITATIONS.**

Source inspection and read-only test execution confirm that the 16-rule `RuleRegistry`, conservative cross-document matching, project-scoped result filtering (`_project_results_filter`), provenance tracking, confidence policy (`min_confidence=0.65`), and RBAC enforcement are intact and pass all **122** executed tests (**2** external skips: `tesseract.exe`, `TEST_POSTGRES_URL`; **0** failures). Specific untested edge cases and reassignment asymmetries are documented honestly below without altering code.

---

## 2. Project Attribution & Document Reassignment Findings

**Inspected:** `_project_results_filter()`, `run_document_validation()`, `get_project_validation_summary()`, `list_project_validation_results()`, `list_project_review_required_findings()` (`backend/app/validation/validation_service.py`); `ValidationResultRecord` (`backend/app/models/validation_result.py`); `associate_document_with_project()`, `remove_document_from_project()` (`backend/app/services/project_service.py`).

- **Behavior on `project_id IS NULL` after reassignment:** `_project_results_filter(project_id, doc_ids)` returns `or_(ValidationResultRecord.project_id == project_id, and_(ValidationResultRecord.project_id.is_(None), ValidationResultRecord.document_id.in_(doc_ids)))`. Consequently, historical results created while a document was unassigned (`project_id IS NULL`) *do* become visible under whichever project currently owns that document (`doc_ids`). By contrast, results created while a document belonged to Project A (`project_id == proj_A`) do **not** leak into Project B when the document is reassigned to Project B.
- **Confirmed Risks (Non-blocking, Documented):**
  1. When a document is removed from Project A without re-validation, `ValidationResultRecord.project_id == proj_A` remains, so Project A's `get_project_validation_summary()` continues counting those rows (`validated_documents` can exceed `total_documents`).
  2. Re-validating the reassigned document in Project B executes `delete(ValidationResultRecord).where(ValidationResultRecord.document_id == doc.id)`, removing Project A's prior findings for that `document_id`.
- **Verification Status of Cases 1–7:**
  - Case 1 (Doc A -> B reassignment), Case 2 (Unassigned `project_id IS NULL` retrieved after reassignment), Case 3 (Project A result queried via Project B), Case 4 (3-document cross-doc finding): **Verified by source inspection; NOT directly covered by an automated test.**
  - Case 5 (Project-wide finding without primary document): **Not supported by schema** (`ValidationResultRecord.document_id` is `nullable=False`); empty project validation returns `400` (`test_projects.py:229`).
  - Case 6 (Document-level retrieval of cross-document findings): **Directly tested** (`test_projects.py:261-265`).
  - Case 7 (Repeated validation without duplicates): **Directly tested** (`test_stage4_validation.py:222`).

---

## 3. Rule-by-Rule Test Evidence Matrix (All 16 Rules)

| Rule ID | Implementation | Test File(s) & Function(s) | Tested Scenarios & Assertions | Missing Scenarios (Unexercised) | Test Type |
|---|---|---|---|---|---|
| `VAL-CH-001` | `chainage_rules.py` | `test_stage4_validation.py::test_chainage_and_structure_rules`, `test_p1_extraction_normalization.py::test_chainage_decimal_km_and_km_plus_m_and_invalid`, `test_phase_d_confidence.py::test_single_entity_rules_downgrade_fail_when_uncertain` | Empty `NOT_EVALUATED`, matching `PASS`, decimal/km+m notations, partial status -> `REVIEW_REQUIRED` | — | Direct |
| `VAL-CH-002` | `chainage_rules.py` | `test_stage4_validation.py::test_chainage_and_structure_rules` | Matched ID conflict -> `FAIL` (`300 m`), unlabelled -> `REVIEW_REQUIRED` | Low-confidence OCR direct case | Direct |
| `VAL-CH-003` | `chainage_rules.py` | `test_phase_h_rules.py::test_val_ch_003_chainage_vs_project_length`, `test_phase_h_boundary_negative_mixed_unit_and_confidence_edge_cases` | Missing length (`NOT_EVALUATED`), km-to-m `PASS`, mismatch `FAIL`, `0.65` `FAIL` vs `0.64` `REVIEW_REQUIRED` | Invalid/negative chainage span, unconvertible length unit, inapplicable rule | Direct + Registry |
| `VAL-GEO-001` | `geometry_rules.py` | `test_stage4_validation.py::test_geometry_and_pavement_rules`, `test_projects.py::test_project_level_cross_document_validation_and_safety` | `1.5 m == 1500 mm` `PASS`, `7.0 vs 7.5` `FAIL`, ambiguous -> `REVIEW_REQUIRED` | — | Direct + Integration |
| `VAL-GEO-002` | `geometry_rules.py` | `test_phase_h_rules.py::test_val_geo_002_width_composition`, `test_phase_h_boundary_negative_mixed_unit_and_confidence_edge_cases` | Missing lane count (`NOT_EVALUATED`), `PASS`, `FAIL`, mixed `cm`/`m` `PASS`, `0` lanes (`REVIEW_REQUIRED`) | Low-confidence OCR direct case | Direct |
| `VAL-PAV-001` | `pavement_rules.py` | `test_stage4_validation.py::test_geometry_and_pavement_rules` | Empty `NOT_EVALUATED`, `50 vs 75 mm` `FAIL`, distinct chainage -> `REVIEW_REQUIRED` | — | Direct |
| `VAL-PAV-002` | `pavement_rules.py` | `test_phase_h_rules.py::test_val_pav_002_total_thickness_arithmetic`, `test_phase_h_boundary_negative_mixed_unit_and_confidence_edge_cases` | Missing total (`NOT_EVALUATED`), exact sum `PASS`, mismatch `FAIL`, negative thickness (`REVIEW_REQUIRED`) | Duplicate conflicting layer thickness, invalid units, low-confidence OCR | Direct |
| `VAL-STR-001` | `structure_rules.py` | `test_stage4_validation.py::test_chainage_and_structure_rules` | Matched ID span conflict -> `FAIL` | Unlabelled structure branch | Direct |
| `VAL-STR-002` | `structure_rules.py` | `test_phase_h_rules.py::test_val_str_002_and_val_drn_001`, `test_phase_h_cross_document_and_api.py::test_phase_h_rule_catalogue_and_project_validation_apis` | `CONFIDENT_MATCH` (`PASS`), `POSSIBLE_MATCH` (`REVIEW_REQUIRED`), API persistence | `AMBIGUOUS_MATCH`, `NO_MATCH`, low-confidence extraction | Direct + Integration |
| `VAL-DRN-001` | `drainage_rules.py` | `test_phase_h_rules.py::test_val_str_002_and_val_drn_001` | Matching culvert inventory (`PASS`), extra culvert in doc-2 (`FAIL`) | Missing supporting doc (`NOT_EVALUATED`), unlabelled culvert (`REVIEW_REQUIRED`), low confidence | Direct |
| `VAL-BOQ-001` | `boq_rules.py` | `test_stage4_validation.py::test_boq_cost_and_explicit_requirement_rules` | Inconsistent units `FAIL`, missing rate/amount | — | Direct |
| `VAL-BOQ-002` | `boq_rules.py` | `test_stage4_validation.py::test_boq_cost_and_explicit_requirement_rules`, `test_phase_d_confidence.py::test_single_entity_rules_downgrade_fail_when_uncertain` | `PASS`, `FAIL`, `REVIEW_REQUIRED`, OCR downgrade | — | Direct + Registry |
| `VAL-BOQ-003` | `boq_rules.py` | `test_phase_h_rules.py::test_val_boq_003_and_val_cost_002`, `test_phase_h_boundary_negative_mixed_unit_and_confidence_edge_cases` | Single item (`NOT_EVALUATED`), conflicting rate (`FAIL`), differing descriptions (`REVIEW_REQUIRED`) | Conflicting units (`FAIL`), identical unit & rate (`PASS`), missing rate (`REVIEW_REQUIRED`) | Direct |
| `VAL-COST-001` | `cost_rules.py` | `test_stage4_validation.py::test_boq_cost_and_explicit_requirement_rules`, `test_p1_extraction_normalization.py::test_cost_unit_normalization_and_validation_equivalence_and_conflict` | Lakh/crore normalization, sum `PASS`/`FAIL` | — | Direct |
| `VAL-COST-002` | `cost_rules.py` | `test_phase_h_rules.py::test_val_boq_003_and_val_cost_002`, `test_phase_h_boundary_negative_mixed_unit_and_confidence_edge_cases` | INR->lakh `PASS`, mismatch `FAIL`, negative BOQ amount (`REVIEW_REQUIRED`) | Missing grand total (`NOT_EVALUATED`), missing BOQ amount (`REVIEW_REQUIRED`), rounding boundary | Direct |
| `VAL-REQ-001` | `requirement_rules.py` | `test_stage4_validation.py::test_boq_cost_and_explicit_requirement_rules`, `test_compliance_engine.py::test_source_verification_gate_and_applicability_in_registry` | `NOT_EVALUATED`, `PASS`, unverified source blocked | — | Direct + Registry |

---

## 4. Security & Project-Isolation Evidence

- **Directly tested:**
  - Unauthenticated `401` on `/api/v1/validation/rules` (`test_phase_h_cross_document_and_api.py:165`), `/api/v1/projects`, `/api/v1/documents` (`test_authorization.py:77-78`).
  - Cross-user `403` on `/api/v1/projects/{id}/validations`, `/validations/summary`, `/validations/review-required` (`test_phase_h_cross_document_and_api.py:190-226`) and document/project CRUD/validate/report endpoints (`test_authorization.py:98-110`).
  - Foreign `related_document_ids` rejected with `400` (`test_projects.py:268-272`).
  - `REVIEWER` membership scoping and `ADMIN` access verified (`test_authorization.py:113-165`).
- **Unverified by direct test on new Phase H endpoints:**
  - Explicit `REVIEWER` and `ADMIN` calls to `/projects/{id}/validations*` and pagination (`page`, `page_size`) / invalid `project_id` (`400`/`404`) on those 3 new endpoints (relies on shared `require_project_access` and `validate_uuid`).

---

## 5. Confidence-Policy Evidence

- **Uniform enforcement:** `RuleRegistry.run_all()` (`registry.py:147-161`) applies `assess_finding_confidence()` to **all 16 rules**; no rule bypasses it.
- **Directly tested (`14 passed in 18.58s`):**
  - Below `0.65` (`0.64`, `0.48`, `0.45`) -> downgrades `FAIL` to `REVIEW_REQUIRED` (`test_phase_h_rules.py`, `test_phase_d_confidence.py`).
  - Exactly `0.65` -> sustains `FAIL` (`test_phase_h_rules.py`).
  - Multiple sources (2 reliable + 1 low-confidence) -> sustains `FAIL` (`test_phase_d_confidence.py:149`).
  - Rule exception -> `ERROR` preserved (`test_stage4_validation.py:204`).
- **Potential Edge Case:** `ExtractedEntityRecord.confidence` is `nullable=False, default=1.0`; if an unsaved in-memory entity were constructed with `confidence=None`, `float(ent.confidence)` in `confidence_policy.py:59` would raise `TypeError`.

---

## 6. Documentation Accuracy

- `phase-h-gap-closure-audit.md`, `phase-h-final-remediation-report.md`, and `phase-h-final-acceptance-audit.md` accurately reflect the source code and `122 passed, 2 skipped, 0 failed, 1 warning` result.
- `phase-h-rule-test-coverage.md` accurately lists tested files, though Section 3 above documents the specific unexercised edge branches (`VAL-STR-002` `AMBIGUOUS_MATCH`/`NO_MATCH`, `VAL-DRN-001` `NOT_EVALUATED`/unlabelled, `VAL-BOQ-003` conflicting units).

---

## 7. Confirmed Defects & Formal Closure Readiness

- **Confirmed Blocking Defects:** **None.**
- **Potential Risks / Unverified Cases:** Documented in Sections 2–5 above, plus external prerequisites (`TEST_POSTGRES_URL`, `tesseract.exe`).
- **Closure Readiness:** **Yes — Phase H is ready for formal closure** under the documented limitations and external dependency register.
