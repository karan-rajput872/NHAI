# Phase I — Implementation Plan
## Engineering Review Workflow, Decision Management, Assignment, Audit History & Evidence Traceability

**Date:** 2026-12-04  
**Baseline:** Phases A–H (`122 passed, 2 skipped, 0 failed, 1 warning`; Alembic head `0006_phase_g_storage_audit`)

---

## 1. Objectives & Design Decisions
Building on `docs/phase-i-architecture-audit.md`:
1. **Durable Finding Identity:** Pair optional `validation_result_id` (`ondelete="SET NULL"`) with deterministic `finding_fingerprint` (SHA-256) and immutable `finding_snapshot` (`JSON`) so revalidation and document deletion never destroy review history.
2. **Separation of Duties (RBAC):**
   - `ACCEPT`, `REJECT`, `REQUEST_CORRECTION`, and `REOPEN` are restricted to `REVIEWER` (project member) and `ADMIN`.
   - Project-owning `ENGINEER` may view, create reviews, assign/reassign, start review, `DEFER`, and `MARK_RESOLVED`, but cannot self-accept or self-reject their own project's findings.
3. **Append-Only Audit Trail:** Every creation, state transition, decision, and assignment change inserts a `FindingReviewActionRecord` in the same DB transaction; ORM `before_update` listener + absence of update/delete APIs enforce append-only semantics at the application/ORM layer.
4. **Optimistic Concurrency:** `FindingReviewRecord.version` (`Integer`, incremented via atomic `WHERE id = :id AND version = :expected_version`) prevents lost updates and returns `409 Conflict` on stale writes.
5. **Auto-Relink on Revalidation:** `run_document_validation()` re-links matching `FindingReviewRecord.validation_result_id` by `(project_id, finding_fingerprint)` after replacing `validation_results`, without altering review status or history.

---

## 2. Implementation Sequence
1. **Models & Migration (`0007_phase_i_review_workflow`):** `FindingReviewRecord`, `FindingReviewActionRecord`.
2. **Service Layer (`review_service.py`):** Fingerprint computation, snapshot builder, centralized state machine, RBAC checks, assignment validation, SQL-aggregated project dashboard summary, and atomic transactions.
3. **Schemas & API (`schemas/review.py`, `api/routes/reviews.py`, `main.py`):** 7 project-scoped / review-scoped endpoints.
4. **Tests & Audit:** Unit, state-machine, concurrency, RBAC, revalidation/lifecycle, migration `0007`, and full Phase A–I regression + security audit.
