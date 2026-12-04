# Phase I — Data Model & Migration Specification

**Migration Revision:** `0007_phase_i_review_workflow` (revises `0006_phase_g_storage_audit`)

---

## 1. `finding_reviews` (`FindingReviewRecord`)
| Column | Type | Constraints / Indexes | Purpose |
|---|---|---|---|
| `id` | `String(36)` | PK | Review UUID |
| `project_id` | `String(36)` | FK `projects.id` (`ON DELETE CASCADE`), `NOT NULL`, indexed | Project isolation & summary scoping |
| `primary_document_id` | `String(36)` | FK `documents.id` (`ON DELETE SET NULL`), nullable, indexed | Primary document reference (retained if doc deleted) |
| `validation_result_id` | `String(36)` | FK `validation_results.id` (`ON DELETE SET NULL`), nullable, indexed | Live link to latest matching validation result |
| `finding_fingerprint` | `String(64)` | `NOT NULL`, indexed | Deterministic SHA-256 finding identity |
| `rule_id` | `String(64)` | `NOT NULL`, indexed | Rule identifier |
| `rule_version` | `String(32)` | `NOT NULL` | Rule version at review creation |
| `validation_category` | `String(48)` | `NOT NULL`, indexed | Engineering category |
| `status` | `String(32)` | `NOT NULL`, default `'OPEN'`, indexed | Current workflow state |
| `latest_decision` | `String(32)` | nullable | Latest recorded decision |
| `assigned_to_user_id` | `String(36)` | FK `users.id` (`ON DELETE SET NULL`), nullable, indexed | Current responsible assignee |
| `created_by_user_id` | `String(36)` | FK `users.id` (`ON DELETE SET NULL`), nullable | Authenticated creator |
| `version` | `Integer` | `NOT NULL`, default `1` | Optimistic concurrency version |
| `target_due_date` | `DateTime(timezone=True)` | nullable | Optional target date for defer/correction |
| `finding_snapshot` | `JSON` | `NOT NULL` | Immutable evidence snapshot |
| `created_at` | `DateTime(timezone=True)` | `NOT NULL` | UTC creation timestamp |
| `updated_at` | `DateTime(timezone=True)` | `NOT NULL` | UTC last update timestamp |
| `resolved_at` | `DateTime(timezone=True)` | nullable | UTC resolution timestamp |

- **Unique Constraint:** `uq_finding_reviews_project_fingerprint` on `(project_id, finding_fingerprint)`
- **Composite Indexes:** `ix_finding_reviews_project_status`, `ix_finding_reviews_assignee_status`, `ix_finding_reviews_project_category`

---

## 2. `finding_review_actions` (`FindingReviewActionRecord`)
Append-only chronological audit trail of creation, state transitions, decisions, and assignments:
- `id` (`String(36)`, PK)
- `review_id` (`String(36)`, FK `finding_reviews.id` `ON DELETE CASCADE`, `NOT NULL`, indexed)
- `actor_user_id` (`String(36)`, FK `users.id` `ON DELETE SET NULL`, nullable, indexed)
- `action_type` (`String(32)`, `NOT NULL`, indexed)
- `previous_status` (`String(32)`, nullable)
- `new_status` (`String(32)`, `NOT NULL`)
- `decision` (`String(32)`, nullable)
- `justification` (`Text`, nullable)
- `previous_assignee_id` (`String(36)`, FK `users.id` `ON DELETE SET NULL`, nullable)
- `new_assignee_id` (`String(36)`, FK `users.id` `ON DELETE SET NULL`, nullable)
- `evidence_references` (`JSON`, nullable)
- `created_at` (`DateTime(timezone=True)`, `NOT NULL`, indexed)
