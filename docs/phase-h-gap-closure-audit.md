# Phase H — Final Gap-Closure Audit

**Date:** 2026-12-04  
**Baseline:** `121 passed, 2 skipped, 0 failed, 1 warning`; Alembic head `0006_phase_g_storage_audit`

---

## 1. Confirmed Defects

1. **Project-Level Validation Attribution & Query Scope (`validation_service.py`, `projects.py`):**
   - `run_document_validation()` persists `ValidationResultRecord` with `document_id=doc.id` and `project_id=active_project_id`, but does not explicitly record `validation_scope` (`single_document` / `cross_document` / `project_wide`), `primary_document_id`, `compared_document_ids`, or `contributing_document_ids` in `attributes` / `evaluation_trace`.
   - `get_project_validation_summary()` and `list_project_review_required_findings()` filter solely by `ValidationResultRecord.document_id.in_(doc_ids)` instead of scoping by `ValidationResultRecord.project_id == proj.id` (with fallback only for unassigned `project_id IS NULL` legacy rows), risking stale cross-project leakage if a document is reassigned.
   - There is no `GET /api/v1/projects/{project_id}/validations` endpoint to retrieve all project-level validation findings directly.
2. **BOQ Schedule/Description Context in `VAL-BOQ-003` (`boq_rules.py`):**
   - `BOQDuplicateItemConsistencyRule` classifies differing units/rates for a repeated `item_number` as `FAIL` even when extracted `description` / `schedule_name` metadata indicates the entries belong to different BOQ items/schedules. Conflicting rates/units across differing descriptions should produce `REVIEW_REQUIRED`.
3. **Non-Positive / Negative Value Guards in `VAL-GEO-002`, `VAL-PAV-002`, `VAL-COST-002`:**
   - `VAL-GEO-002` does not guard `number_of_lanes <= 0` or `lane_width <= 0` / `carriageway_width <= 0`.
   - `VAL-PAV-002` does not guard negative/zero layer or total thickness values.
   - `VAL-COST-002` does not guard negative BOQ or grand-total amounts.

---

## 2. Potential Risks (Documented, Not Altered Unnecessarily)
- **Primary document FK on `ValidationResultRecord`:** `document_id` is `nullable=False` (`ForeignKey("documents.id", ondelete="CASCADE")`). Removing or making `document_id` nullable is unnecessary and would break existing document-level queries and require a schema migration. Keeping `document_id = primary_document_id` while recording `validation_scope`, `compared_document_ids`, and `contributing_document_ids` in `attributes` preserves 100% backward compatibility with Phases C–G.

---

## 3. Test-Coverage Gaps Identified
- Boundary & negative-input tests for `VAL-CH-003`, `VAL-GEO-002`, `VAL-PAV-002`, `VAL-STR-002`, `VAL-DRN-001`, `VAL-BOQ-003`, and `VAL-COST-002`.
- 3-document project validation, `contributing_document_ids` attribution, `GET /api/v1/projects/{project_id}/validations`, `REVIEWER`/`ADMIN` RBAC checks, and exact `confidence == 0.65` boundary tests.

---

## 4. Existing Correct Behavior Preserved
- All 16 rule IDs, versions (`1.0.0`), `RuleRegistry` verification gate, `assess_finding_confidence()` (`min_confidence=0.65`), and Alembic `0001`–`0006` remain intact.

---

## 5. Deferred Items (External Dependencies)
- Live PostgreSQL (`TEST_POSTGRES_URL`), real Tesseract (`tesseract.exe`), and verified IRC/MoRTH/SOR standards.
