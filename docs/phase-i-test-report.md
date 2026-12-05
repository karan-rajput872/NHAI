# Phase I — Test Report

**Targeted Phase I Suite:** `cd backend; .\.venv\Scripts\python.exe -m pytest tests/test_phase_i_migrations.py tests/test_phase_i_review_workflow.py tests/test_phase_i_authorization.py tests/test_phase_i_residual_hardening.py -v`  
-> **7 passed, 0 failed**

**Full Backend Regression:** `cd backend; .\.venv\Scripts\python.exe -m pytest -v -rs`  
-> **129 passed, 2 skipped, 0 failed, 1 warning in 78.85s (0:01:18)**

---

## 1. Phase I Test Coverage
- `tests/test_phase_i_migrations.py` (2 tests):
  - `test_alembic_upgrade_0007_matches_metadata_and_downgrade`: Fresh `0001 -> 0007` upgrade, `compare_metadata == []`, clean `downgrade` to `0006`.
  - `test_phase_g_0006_upgrades_to_0007_preserving_records`: `0006 -> 0007` preserves existing users, projects, and documents.
- `tests/test_phase_i_review_workflow.py` (1 comprehensive E2E test):
  - Review creation, duplicate `409` rejection, non-member assignee `400` rejection, assignment + reassignment, stale `expected_version` `409` conflict, mandatory justification `422`, invalid transition `409`, `START_REVIEW -> ACCEPT -> MARK_RESOLVED -> REOPEN`, chronological `history` verification, `summary` reconciliation, revalidation preservation + `validation_result_id` auto-relink, append-only `before_update` `RuntimeError`, and document deletion preserving `finding_snapshot`.
- `tests/test_phase_i_authorization.py` (1 comprehensive RBAC test):
  - `401` unauthenticated, `400` cross-project `validation_result_id`, `403` cross-user & non-member on all review endpoints, `403` owning `ENGINEER` self-accept denial, `403` `REVIEWER` assignment denial, `REVIEWER` `ACCEPT` & `ADMIN` `REOPEN` allowance.

- `tests/test_phase_i_residual_hardening.py` (3 tests):
  - `test_db_triggers_block_direct_sql_and_bulk_orm_mutations_on_action_history`: ORM delete `RuntimeError`, bulk ORM `update`/`delete` `IntegrityError`, direct SQL `UPDATE`/`DELETE` `IntegrityError`, intact history & new `INSERT` success.
  - `test_safe_relinking_rejects_material_changes_ambiguity_and_cross_project`: Rejects relink on changed `observed_value` (Case C), changed `rule_version` (Case J), ambiguous duplicate candidates (Case E/F), cross-project candidate (Case I); safely relinks on unique compatible match (Case A/B).
  - `test_project_deletion_cascade_and_action_rollback_safety`: Failure injection (`db.commit` rollback preserves `OPEN` & `version=1`), and `delete_project` cascades `finding_reviews`/`finding_review_actions` cleanly while preserving `DocumentRecord` (`project_id=None`).

## 2. Skipped Tests (Unchanged External Prerequisites)
1. `tests/test_ocr.py::test_real_tesseract_ocr_scanned_rotated_table_and_stage3` (`tesseract.exe` unavailable).
2. `tests/test_phase_e_postgres_integration.py::test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d` (`TEST_POSTGRES_URL` unavailable).
