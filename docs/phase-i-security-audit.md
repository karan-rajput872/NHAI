# Phase I — Security & Quality Audit

**Audit Scope:** `backend/app/models/finding_review.py`, `backend/app/services/review_service.py`, `backend/app/api/routes/reviews.py`, `backend/app/schemas/review.py`, `backend/alembic/versions/0007_phase_i_review_workflow.py`

---

## 1. Security Checklist Results
- **Authentication:** All 7 endpoints require `get_current_active_user` (`401` when missing/invalid).
- **IDOR & Cross-Project Isolation:** `/api/v1/reviews/{review_id}*` loads `FindingReviewRecord` and immediately enforces `require_project_access(db, current_user, review.project_id, write=False)`. `create_finding_review()` rejects `validation_result_id` from a different `project_id` (`400`).
- **Separation of Duties (Privilege Escalation):** `_TRANSITION_MATRIX` in `review_service.py` restricts `ACCEPT`, `REJECT`, `REQUEST_CORRECTION`, and `REOPEN` to `ADMIN` or project-member `REVIEWER`; owning `ENGINEER` receives `403`. `assign_review()` restricts assignment/reassignment to `ADMIN` or owning `ENGINEER`; `REVIEWER` receives `403`.
- **Actor Spoofing:** `actor_user_id` and `created_by_user_id` are always taken from JWT `current_user.id`, never from request payloads.
- **Assignee Validation:** `_validate_assignee()` verifies the target user exists, is active, and is an `ADMIN`, project owner, or explicit `ProjectMembershipRecord` member.
- **Optimistic Concurrency & Duplicate Prevention:** `UniqueConstraint("project_id", "finding_fingerprint")` prevents duplicate active reviews (`409`); atomic `UPDATE ... WHERE id = :id AND version = :expected_version` prevents lost updates (`409`).
- **Audit Immutability:** `FindingReviewActionRecord` has no update/delete endpoints, enforces ORM `before_update` and `before_delete` listeners raising `RuntimeError`, and enforces SQLite `BEFORE UPDATE` / `BEFORE DELETE` triggers (`0008_phase_i_residual_hardening`) blocking direct SQL and bulk ORM mutations (`IntegrityError`), while allowing parent project `ON DELETE CASCADE`.
- **Safe Relinking:** `relink_reviews_after_revalidation()` requires a unique (`len(candidates) == 1`) and materially compatible (`rule_version`, `observed_value`, `expected_value`, `validation_status`, `primary_document_id`) match before updating `validation_result_id`.
- **Query Performance:** `get_project_review_summary()` uses SQL `GROUP BY` / `COUNT` queries without N+1 loops.

## 2. Findings Classification
- **CRITICAL / HIGH:** None.
- **FIXED AND VERIFIED:**
  1. Direct SQL / bulk ORM mutation of `finding_review_actions` (closed via SQLite triggers in `0008_phase_i_residual_hardening` + ORM `before_delete`).
  2. Unsafe relinking on ambiguous candidates or materially changed `observed_value` / `rule_version` (closed in `review_service.py:relink_reviews_after_revalidation`).
- **LOW / INFORMATIONAL:**
  1. Live PostgreSQL `0007`/`0008` migration and trigger execution remain blocked by missing `TEST_POSTGRES_URL`.
