# Phase H — Final Remediation Report

**Verdict:** **PHASE H REMEDIATION ACCEPTED WITH DOCUMENTED LIMITATIONS**  
**Regression Result:** `122 passed, 2 skipped, 0 failed, 1 warning in 91.07s`

---

## 1. Confirmed Defects Fixed
1. **Project-Level Validation Attribution & Query Scope (`base.py`, `registry.py`, `validation_service.py`, `projects.py`, `schemas/validation.py`):**
   - `RuleRegistry._attach_trace()` and `build_evaluation_trace()` now explicitly persist `validation_scope` (`single_document`, `cross_document`, or `project_wide`), `primary_document_id`, `compared_document_ids`, and `contributing_document_ids` inside `attributes` and `attributes["evaluation_trace"]`.
   - `get_project_validation_summary()`, `list_project_review_required_findings()`, and the new `list_project_validation_results()` (`GET /api/v1/projects/{project_id}/validations`) now scope queries via `_project_results_filter(project_id, doc_ids)` (`project_id == proj.id` OR unassigned `project_id IS NULL` rows for project docs), preventing stale cross-project leakage if a document is reassigned.
2. **BOQ Schedule/Description Context (`VAL-BOQ-003` in `boq_rules.py`):**
   - `BOQDuplicateItemConsistencyRule` now inspects `description` / `item_description` attributes; repeated `item_number` entries with differing descriptions produce `REVIEW_REQUIRED` rather than a false `FAIL`.
3. **Non-Positive / Negative Value Guards (`geometry_rules.py`, `pavement_rules.py`, `cost_rules.py`):**
   - `VAL-GEO-002` rejects `<= 0` width or lane count with `REVIEW_REQUIRED`.
   - `VAL-PAV-002` rejects `<= 0` layer or total thickness with `REVIEW_REQUIRED`.
   - `VAL-COST-002` rejects `< 0` BOQ or grand-total amounts with `REVIEW_REQUIRED`.

---

## 2. Modified Files
- `backend/app/validation/base.py`
- `backend/app/validation/registry.py`
- `backend/app/validation/validation_service.py`
- `backend/app/validation/boq_rules.py`
- `backend/app/validation/geometry_rules.py`
- `backend/app/validation/pavement_rules.py`
- `backend/app/validation/cost_rules.py`
- `backend/app/schemas/validation.py`
- `backend/app/api/routes/projects.py`
- `backend/tests/test_phase_h_rules.py`
- `backend/tests/test_phase_h_cross_document_and_api.py`

---

## 3. Verification Commands & Results
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v -rs` -> **`122 passed, 2 skipped, 0 failed, 1 warning in 91.07s`**
  - Skipped: `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` (`tesseract.exe` unavailable) and `test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d` (`TEST_POSTGRES_URL` unavailable).

---

## 4. External Dependency Register
- **PostgreSQL:** `TEST_POSTGRES_URL` not configured; live PostgreSQL integration unverified.
- **Tesseract:** `tesseract.exe` unavailable; live scanned/rotated OCR unverified.
- **Engineering Standards (Deferred):** IRC geometric design limits, IRC:37/58 crust adequacy, hydrological discharge/return-period adequacy, and regional SOR rate benchmarking require verified authoritative sources and additional extracted inputs.
