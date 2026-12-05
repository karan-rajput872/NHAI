# Phase I-A — Architecture & Requirements Audit
## Engineering Review Workflow & Decision Traceability

**Audit Mode:** Strictly READ-ONLY source inspection  
**Baseline:** Phases A–H complete (`122 passed, 2 skipped, 0 failed, 1 warning`; Alembic head `0006_phase_g_storage_audit`)  
**Verdict:** **READY FOR PHASE I-B**

---

## 1. Executive Verdict

**READY FOR PHASE I-B.**

The existing FastAPI + SQLAlchemy 2.x + Alembic + Phase F RBAC + Phase H validation architecture is well-structured to integrate a project-scoped **Engineering Review Workflow & Decision Traceability** subsystem via an additive Alembic migration (`0007`).

**Critical architectural discovery (verified by source inspection):**  
`run_document_validation()` (`backend/app/validation/validation_service.py:210-214`) **deletes and replaces** all `ValidationResultRecord` rows for `document_id` on every validation run, generating new UUID primary keys. Therefore, a durable Phase I review record **cannot** rely solely on `validation_result_id` as its identity; it must pair an optional nullable `validation_result_id` (`ondelete="SET NULL"`) with a deterministic **`finding_fingerprint`** and an immutable **`finding_snapshot` (JSON)**.

---

## 2. Actual Repository Structure Inspected

- **Entry point & routers (`backend/app/main.py`):** `create_app()`, `lifespan()`, including `health_router`, `auth_router`, `users_router`, `documents_router`, `extraction_router`, `validation_router`, `validation_catalogue_router`, `observations_router`, `projects_router`, `reports_router`, `standards_router`, `admin_storage_router`.
- **Database & migrations:** `backend/app/core/database.py`, `backend/app/core/migrations.py`, `backend/alembic/env.py`, `backend/alembic/versions/0001_*` through `0006_phase_g_storage_audit.py`.
- **Models (`backend/app/models/`):** `user.py`, `project.py`, `project_membership.py`, `document.py`, `extracted_entity.py`, `validation_result.py`, `observation.py`, `standard_source.py`, `storage_audit.py`.
- **Auth & RBAC (`backend/app/core/`):** `auth.py` (`get_current_active_user`, `require_admin`, `require_engineer_or_admin`), `authorization.py` (`authorize_project_read`, `authorize_project_write`, `authorize_document_read`, `authorize_document_write`, `authorize_document_observation_review`, `require_project_access`, `require_document_access`, `get_project_membership`).
- **Validation & Observations:** `backend/app/validation/` (`base.py`, `registry.py`, `comparison.py`, `confidence_policy.py`, `validation_service.py`), `backend/app/api/routes/validation.py`, `backend/app/api/routes/projects.py`, `backend/app/api/routes/observations.py`, `backend/app/schemas/validation.py`.

---

## 3. Files, Classes, and Functions Inspected

| Component | Exact Symbols Inspected | Verification Basis |
|---|---|---|
| Validation persistence | `ValidationResultRecord`, `run_document_validation()`, `_project_results_filter()`, `get_project_validation_summary()`, `list_project_validation_results()`, `list_project_review_required_findings()` | Verified by source inspection + `test_stage4_validation.py`, `test_phase_h_cross_document_and_api.py` |
| Validation engine | `RuleRegistry.run_all()`, `build_source_reference()`, `build_evaluation_trace()`, `assess_finding_confidence()`, `match_structures_conservatively()` | Verified by source inspection + `test_phase_h_rules.py`, `test_phase_d_confidence.py` |
| Stage 5 observations | `ReviewObservationRecord`, `ObservationEvidenceRecord`, `observations.py` | Verified by source inspection (`validation_result_id` uses `ondelete="SET NULL"`) |
| Project & document lifecycle | `ProjectRecord`, `DocumentRecord`, `ProjectMembershipRecord`, `delete_project()`, `associate_document_with_project()`, `remove_document_from_project()` | Verified by source inspection + `test_projects.py` |
| Authorization | `require_project_access()`, `authorize_project_read()`, `authorize_project_write()`, `authorize_document_observation_review()` | Verified by source inspection + `test_authorization.py` |
| Audit patterns | `StorageCleanupAuditRecord`, `StorageQuarantineItemRecord` | Verified by source inspection + `test_phase_g_migrations.py` |

---

## 4. Current Architecture & Integration Points

```
Document (PDF) -> Extraction -> ExtractedEntityRecord -> RuleRegistry (16 rules)
  -> ValidationResultRecord (replaced per document_id on revalidation)
       |--> Stage 5: ReviewObservationRecord (document-scoped, no history table)
       |--> Phase I Integration Point:
            FindingReviewRecord (project-scoped, durable finding_fingerprint + snapshot)
              └── ReviewActionRecord (append-only decision & assignment audit trail)
```

Phase I integrates cleanly **downstream of `ValidationResultRecord`** without altering `RuleRegistry`, Stage 4 persistence, or Stage 5 `ReviewObservationRecord`.

---

## 5. Finding Identity Analysis (Inspection Task B)

1. **Uniqueness today:** `ValidationResultRecord.id` is a random `UUID4` (`primary_key=True`).
2. **Stability across revalidation:** **Not stable.** `run_document_validation()` (`validation_service.py:210-214`) executes `DELETE FROM validation_results WHERE document_id = :doc_id` and inserts new rows with new UUIDs.
3. **Distinguishing multiple findings from the same rule & document:** Rules such as `VAL-STR-001`, `VAL-STR-002`, `VAL-GEO-001`, `VAL-PAV-001`, and `VAL-BOQ-003` emit multiple findings per document, distinguished by `attributes["match_key"]`, `source_entity_ids`, or `field_name`/`summary`.
4. **Recommended durable identity:**
   - Store `validation_result_id` as `String(36), ForeignKey("validation_results.id", ondelete="SET NULL"), nullable=True` (for live linkage when the row exists).
   - Compute a deterministic `finding_fingerprint` (`String(64)` SHA-256 hex) from:
     `(project_id, primary_document_id, rule_id, validation_category, match_key_or_sorted_entity_ids, normalized_target_key)`.
   - Enforce `UniqueConstraint("project_id", "finding_fingerprint", name="uq_finding_reviews_project_fingerprint")` (or partial unique index on active non-resolved reviews if multiple historical cycles are ever desired; single review per `(project_id, finding_fingerprint)` with `REOPENED` transition is cleaner and prevents duplicates).
   - Store `finding_snapshot` (`JSON`, captured at review creation and optionally refreshed on re-link) so review evidence remains intact even after revalidation or document deletion.

---

## 6. Revalidation & Historical Retention Analysis

- **On revalidation:** `ValidationResultRecord` rows are replaced (`ondelete="SET NULL"` clears `validation_result_id` on `FindingReviewRecord`). Optionally, `run_document_validation()` (or a post-validation hook) can re-link `validation_result_id` by matching `(project_id, finding_fingerprint)` without modifying review state or `ReviewActionRecord` history.
- **On document deletion:** If `FindingReviewRecord.primary_document_id` uses `ForeignKey("documents.id", ondelete="SET NULL"), nullable=True` and `project_id` uses `ForeignKey("projects.id", ondelete="CASCADE")` (or `SET NULL`), deleting a document preserves the review decision and `finding_snapshot` under the project.

---

## 7. Project / Document Lifecycle Analysis (Inspection Task C)

- **Single-project ownership:** Verified in `DocumentRecord.project_id` (`nullable=True`, `ondelete="SET NULL"`) and `associate_document_with_project()` (`project_service.py:272-275` raises `ProjectConflictError` if already in another project).
- **Project deletion:** `delete_project()` (`project_service.py:217-224`) sets `DocumentRecord.project_id = None` and preserves documents; `ValidationResultRecord.project_id` has `ondelete="SET NULL"`.
- **Document reassignment:** When a document moves from Project A to Project B (`remove_document_from_project` -> `associate_document_with_project`), existing `ValidationResultRecord` rows with `project_id == proj_A` stay scoped to Project A (`_project_results_filter`), while `FindingReviewRecord` rows anchored to `project_id == proj_A` remain under Project A with their `finding_snapshot` intact.

---

## 8. RBAC Permission Matrix (Inspection Task D)

Grounded in `backend/app/core/authorization.py` (`is_admin`, `authorize_project_read`, `authorize_project_write`, `authorize_document_observation_review`, `get_project_membership`) and `ProjectMembershipRecord.membership_role` (`REVIEWER`, `CONTRIBUTOR`):

| Operation | ADMIN | ENGINEER (Project Owner) | ENGINEER (Non-Owner / Non-Member) | REVIEWER (Project Member) | REVIEWER (Non-Member) |
|---|---|---|---|---|---|
| View review / history / summary | **Allow** | **Allow** | **Deny (403)** | **Allow** | **Deny (403)** |
| Create review | **Allow** | **Allow** | **Deny (403)** | **Allow** | **Deny (403)** |
| Assign / Reassign review | **Allow** | **Allow** | **Deny (403)** | **Deny (403)** | **Deny (403)** |
| Record decision (`ACCEPT` / `REJECT` / `DEFER` / `REQUEST_CORRECTION`) | **Allow** | **Design Choice*** | **Deny (403)** | **Allow** | **Deny (403)** |
| Mark resolved (`MARK_RESOLVED`) | **Allow** | **Allow** | **Deny (403)** | **Allow** | **Deny (403)** |
| Reopen (`REOPEN`) | **Allow** | **Allow** (if owner) | **Deny (403)** | **Allow** | **Deny (403)** |

*\*Note:* Existing `authorize_document_observation_review()` (`authorization.py:110-131`) allows **both** `ADMIN`, owning `ENGINEER`, and member `REVIEWER` to review observations. Phase I-B should confirm whether owning `ENGINEER` may record `ACCEPT`/`REJECT` on their own project or whether `ACCEPT`/`REJECT` is restricted to `REVIEWER` + `ADMIN` (recommended for separation of duties).

---

## 9. Recommended Review State Machine (Inspection Task F)

Minimal deterministic state machine:
- **States:** `OPEN`, `UNDER_REVIEW`, `REQUIRES_CORRECTION`, `DEFERRED`, `DECISION_RECORDED`, `RESOLVED`, `REOPENED`
- **Decisions / Actions:** `START_REVIEW`, `ACCEPT` -> `DECISION_RECORDED` (or `RESOLVED`), `REJECT` -> `DECISION_RECORDED`, `DEFER` -> `DEFERRED`, `REQUEST_CORRECTION` -> `REQUIRES_CORRECTION`, `MARK_RESOLVED` -> `RESOLVED`, `REOPEN` -> `REOPENED`, `ASSIGN` / `REASSIGN` (state-preserving or `OPEN` -> `UNDER_REVIEW`).
- **Permitted Transitions:**
  - `OPEN` -> `UNDER_REVIEW` | `DECISION_RECORDED` | `DEFERRED` | `REQUIRES_CORRECTION`
  - `UNDER_REVIEW` -> `DECISION_RECORDED` | `DEFERRED` | `REQUIRES_CORRECTION` | `RESOLVED`
  - `REQUIRES_CORRECTION` -> `UNDER_REVIEW` | `RESOLVED` | `DEFERRED`
  - `DEFERRED` -> `UNDER_REVIEW` | `REOPENED` | `RESOLVED`
  - `DECISION_RECORDED` -> `RESOLVED` | `REOPENED`
  - `RESOLVED` -> `REOPENED` (requires mandatory justification)
  - `REOPENED` -> `UNDER_REVIEW` | `DECISION_RECORDED` | `DEFERRED` | `REQUIRES_CORRECTION` | `RESOLVED`
- **Mandatory justification:** Required (non-empty `reason`/`comment`) for `ACCEPT`, `REJECT`, `DEFER`, `REQUEST_CORRECTION`, `MARK_RESOLVED`, and `REOPEN`.

---

## 10. Recommended Database Schema (Inspection Task G)

Two new additive tables in sequential Alembic migration `0007_phase_i_review_workflow.py` (`down_revision = "0006_phase_g_storage_audit"`):

1. **`finding_reviews`**
   - `id` (`String(36)`, PK)
   - `project_id` (`String(36)`, `ForeignKey("projects.id", ondelete="CASCADE")`, `nullable=False`, indexed)
   - `primary_document_id` (`String(36)`, `ForeignKey("documents.id", ondelete="SET NULL")`, `nullable=True`, indexed)
   - `validation_result_id` (`String(36)`, `ForeignKey("validation_results.id", ondelete="SET NULL")`, `nullable=True`, indexed)
   - `finding_fingerprint` (`String(64)`, `nullable=False`, indexed)
   - `rule_id` (`String(64)`, `nullable=False`, indexed)
   - `rule_version` (`String(32)`, `nullable=False`)
   - `validation_category` (`String(48)`, `nullable=False`, indexed)
   - `status` (`String(32)`, `nullable=False`, default `"OPEN"`, indexed)
   - `latest_decision` (`String(32)`, `nullable=True`)
   - `assigned_to_user_id` (`String(36)`, `ForeignKey("users.id", ondelete="SET NULL")`, `nullable=True`, indexed)
   - `created_by_user_id` (`String(36)`, `ForeignKey("users.id", ondelete="SET NULL")`, `nullable=True`)
   - `version` (`Integer`, `nullable=False`, default `1`) — optimistic concurrency counter
   - `finding_snapshot` (`JSON`, `nullable=False`)
   - `created_at`, `updated_at`, `resolved_at` (`DateTime(timezone=True)`)
   - **Constraint:** `UniqueConstraint("project_id", "finding_fingerprint", name="uq_finding_reviews_project_fingerprint")`
   - **Indexes:** `(project_id, status)`, `(assigned_to_user_id, status)`.

2. **`finding_review_actions`** (append-only audit & assignment history)
   - `id` (`String(36)`, PK)
   - `review_id` (`String(36)`, `ForeignKey("finding_reviews.id", ondelete="CASCADE")`, `nullable=False`, indexed)
   - `actor_user_id` (`String(36)`, `ForeignKey("users.id", ondelete="SET NULL")`, `nullable=True`, indexed)
   - `action_type` (`String(32)`, `nullable=False`, indexed) — e.g., `CREATED`, `ASSIGNED`, `REASSIGNED`, `DECISION`, `STATUS_CHANGE`, `REOPENED`
   - `decision` (`String(32)`, `nullable=True`)
   - `from_status` (`String(32)`, `nullable=True`)
   - `to_status` (`String(32)`, `nullable=False`)
   - `assigned_to_user_id` (`String(36)`, `ForeignKey("users.id", ondelete="SET NULL")`, `nullable=True`)
   - `justification` (`Text`, `nullable=True`)
   - `action_metadata` (`JSON`, `nullable=True`)
   - `created_at` (`DateTime(timezone=True)`, `nullable=False`, indexed)

*Note on separate assignment table:* Recording `ASSIGNED`/`REASSIGNED` events inside `finding_review_actions` with `assigned_to_user_id` avoids a third redundant table while preserving full chronological assignment history.

---

## 11. Recommended API Contract (Inspection Task H)

All under `/api/v1/projects/{project_id}/reviews` (and `/api/v1/reviews/{review_id}` or nested under `/projects/{project_id}/reviews/{review_id}` for strict project scoping; **nested `/projects/{project_id}/reviews/*` is recommended** to enforce `require_project_access` on every route):

1. `POST /api/v1/projects/{project_id}/reviews` — Create review from `validation_result_id` (`201 Created`, `409 Conflict` on duplicate fingerprint, `400`/`403`/`404`).
2. `GET /api/v1/projects/{project_id}/reviews` — Paginated list with `status`, `assigned_to_user_id`, `rule_id`, `validation_category` filters (`200 OK`).
3. `GET /api/v1/projects/{project_id}/reviews/summary` — Counts by status, decision, and assignee (`200 OK`).
4. `GET /api/v1/projects/{project_id}/reviews/{review_id}` — Review detail + `finding_snapshot` (`200 OK`).
5. `POST /api/v1/projects/{project_id}/reviews/{review_id}/assign` — Assign/reassign to an authorized project member/owner (`200 OK`, `409` on version conflict, `403` for `REVIEWER`).
6. `POST /api/v1/projects/{project_id}/reviews/{review_id}/decisions` — Execute state transition / decision with `expected_version` and mandatory `justification` (`200 OK`, `409` on invalid transition or stale version, `422` on missing justification).
7. `GET /api/v1/projects/{project_id}/reviews/{review_id}/history` — Append-only chronological `finding_review_actions` list (`200 OK`).

---

## 12. Audit-History Design (Inspection Task E)

- **Application-level:** Service layer only exposes `INSERT` into `finding_review_actions`; no `UPDATE` or `DELETE` service methods exist.
- **Database-level:** On PostgreSQL, optional `BEFORE UPDATE OR DELETE` trigger can enforce immutability (for SQLite, SQLAlchemy `before_update`/`before_delete` event listeners on `FindingReviewActionRecord` + migration-safe triggers if desired, though `CASCADE` on parent `FindingReviewRecord` deletion must be accounted for if SQLite triggers are used).
- **Limitation:** Direct SQLite superuser/file access can always bypass DB triggers; application + ORM event guards + `ADMIN`-only DB access provide defense in depth.

---

## 13. Concurrency Strategy (Inspection Task I)

- **Duplicate review creation:** Enforced at DB level via `UniqueConstraint("project_id", "finding_fingerprint")`; service catches `IntegrityError` and returns `409 Conflict`.
- **Simultaneous decisions / assignment races:** Enforced via **optimistic concurrency control** (`WHERE id = :id AND version = :expected_version` incrementing `version = version + 1`); `rowcount == 0` raises `409 Conflict` instead of silent last-writer-wins.
- **Revalidation during review:** `validation_result_id` uses `ondelete="SET NULL"`; `finding_snapshot` preserves the reviewed evidence.

---

## 14. Security Risks (Inspection Task I)

- **IDOR across projects:** Mitigated by nesting routes under `/projects/{project_id}/reviews/{review_id}` and verifying `review.project_id == proj.id` after `require_project_access()`.
- **Assignment to non-members:** Assignment endpoint must verify `assigned_to_user_id` exists, `is_active=True`, and has read access to `proj.id` (ADMIN, project owner, or `ProjectMembershipRecord`).
- **Actor spoofing:** `actor_user_id` and `created_by_user_id` must always come from `current_user.id` (JWT), never from request payloads.

---

## 15. Migration Compatibility

- Current head: `0006_phase_g_storage_audit`.
- Proposed `0007_phase_i_review_workflow.py` uses portable `String(36)`, `Integer`, `Text`, `DateTime(timezone=True)`, and `JSON` types compatible with both SQLite and PostgreSQL, with `upgrade()` and `downgrade()` tested via `alembic` + `compare_metadata`.

---

## 16. Detailed Test Strategy (Inspection Task J)

- **Existing reusable fixtures/tests:** `tests/test_authorization.py` (`_setup_env`), `tests/test_phase_h_cross_document_and_api.py`, `tests/test_phase_g_migrations.py`.
- **New test suites required in Phase I-B:**
  - `test_phase_i_migrations.py`: `0006` -> `0007` upgrade, `compare_metadata == []`, Phase H data preservation.
  - `test_phase_i_state_machine.py`: all valid & invalid transitions, mandatory justification, `version` optimistic locking conflict (`409`), duplicate fingerprint (`409`).
  - `test_phase_i_revalidation_and_lifecycle.py`: revalidation (`delete` + recreate `validation_results`) preserving `FindingReviewRecord` and `FindingReviewActionRecord`, document deletion preserving snapshot, project deletion cleanup.
  - `test_phase_i_authorization.py`: direct endpoint tests for `401` unauth, `403` cross-user, `403` `REVIEWER` assignment denial, `REVIEWER` member decision allowance, `ADMIN` access, and invalid assignee rejection.

---

## 17. Explicit Exclusions

- No frontend UI changes.
- No AI-based automatic approval/rejection.
- No modification to `0001`–`0006` migrations or `RuleRegistry` rules.
- No PostgreSQL/Tesseract system installation.

---

## 18. Unresolved Decisions for Phase I-B

1. **Engineer self-approval:** Confirm whether project-owning `ENGINEER` may record `ACCEPT`/`REJECT` on their own project's findings, or whether `ACCEPT`/`REJECT` is restricted to `REVIEWER` + `ADMIN` (recommended for audit independence).
2. **Terminal vs reopenable `DECISION_RECORDED` / `RESOLVED`:** Confirm whether `REOPEN` is permitted for `REVIEWER` + `ADMIN`, or `ADMIN` only.
3. **Auto-relink on revalidation:** Confirm whether `run_document_validation()` should automatically update `FindingReviewRecord.validation_result_id` by matching `finding_fingerprint` after revalidation.

---

## 19. Prioritized Phase I-B Implementation Plan

1. Add `FindingReviewRecord` and `FindingReviewActionRecord` models + `0007_phase_i_review_workflow.py` migration.
2. Implement deterministic `compute_finding_fingerprint()` and `finding_snapshot` builder.
3. Implement `review_service.py` with state machine, optimistic concurrency (`version`), RBAC checks, and append-only action logging.
4. Add `/api/v1/projects/{project_id}/reviews*` routes and Pydantic schemas.
5. Write full Phase I unit, lifecycle, concurrency, RBAC, and migration tests and run complete backend regression.

---

**READY FOR PHASE I-B.**
