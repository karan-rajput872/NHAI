# Phase F — Authentication, JWT Security & RBAC Audit (`Gate 1`)

## 1. Existing API Endpoints & Current Access Patterns
All endpoints are mounted under `/api/v1` (`app/main.py`):

| Router | Endpoints | Current Auth | Target Phase F Access |
| :--- | :--- | :--- | :--- |
| `health.py` | `GET /health` | Public | **Public** (no credentials/URLs leaked) |
| `auth.py` *(new)* | `POST /auth/login`, `GET /auth/me` | N/A | `/auth/login` **Public**; `/auth/me` **Authenticated** |
| `users.py` *(new)* | `POST /users`, `GET /users`, `GET /users/{user_id}`, `PATCH /users/{user_id}` | N/A | **ADMIN only** |
| `projects.py` | `POST /projects`, `GET /projects`, `GET/PATCH/DELETE /projects/{project_id}`, `GET /projects/{project_id}/documents`, `POST/DELETE /projects/{project_id}/documents/{document_id}`, `POST /projects/{project_id}/validate` | Unauthenticated | **Authenticated + Project Ownership / Membership / ADMIN** (memberships managed via `/projects/{project_id}/members`) |
| `documents.py` | `POST /documents`, `POST /documents/{id}/process`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/status`, `GET /documents/{id}/pages`, `GET /documents/{id}/pages/{n}`, `GET /documents/{id}/tables`, `DELETE /documents/{id}` | Unauthenticated | **Authenticated + Document Ownership / Project Membership / ADMIN** |
| `extraction.py` | `POST /documents/{id}/extract`, `GET /documents/{id}/extraction`, `GET /documents/{id}/extraction/summary`, `GET /documents/{id}/entities/{entity_id}` | Unauthenticated | **Authenticated + Document Ownership / Project Membership / ADMIN** |
| `validation.py` | `POST /documents/{id}/validate`, `GET /documents/{id}/validations`, `GET /documents/{id}/validations/summary`, `GET /documents/{id}/validations/{validation_id}` | Unauthenticated | **Authenticated + Document Ownership / Project Membership / ADMIN** |
| `observations.py` | `POST /documents/{id}/observations/generate`, `GET /documents/{id}/observations`, `GET /documents/{id}/observations/summary`, `GET /documents/{id}/observations/{obs_id}`, `GET /documents/{id}/observations/{obs_id}/evidences`, `PATCH /documents/{id}/observations/{obs_id}/review` | Unauthenticated | **Authenticated + Document Ownership / Project Membership / ADMIN** (`PATCH .../review` requires `REVIEWER` on assigned project, `ENGINEER` owner, or `ADMIN`) |
| `reports.py` | `GET /documents/{id}/reports/pdf`, `GET /documents/{id}/reports/docx`, `GET /documents/{id}/reports/excel` | Unauthenticated | **Authenticated + Document Ownership / Project Membership / ADMIN** |
| `standards.py` | `GET /standards`, `GET /standards/readiness`, `GET /standards/{id}`, `POST /standards`, `PATCH /standards/{id}`, `POST /standards/{id}/verify`, `POST /standards/{id}/deprecate` | Read/create/patch unauthenticated; verify/deprecate gated by `X-Standards-Admin-Token` | Read (`GET`): **Authenticated** (all active roles); `POST/PATCH`: **ENGINEER or ADMIN**; `/verify` & `/deprecate`: **ADMIN role** (and preserves existing `standards_admin_verification_enabled` / `X-Standards-Admin-Token` check when configured) |

---

## 2. Existing Ownership Relationships & Gaps
- `projects` currently has **no** `owner_user_id` column.
- `documents` currently has **no** `owner_user_id` column (only `project_id -> projects.id ON DELETE SET NULL`).
- There is **no** `users` table and **no** `project_memberships` table to scope `REVIEWER` access to specific projects.
- All document, extraction, validation, observation, project, and report endpoints accept raw UUIDs without checking caller identity or ownership.

---

## 3. Tables Requiring User Relationships
1. **`users`** *(new)*: `id`, `email` (unique, normalized lowercase, indexed), `hashed_password`, `full_name`, `role` (`ADMIN` | `ENGINEER` | `REVIEWER`), `is_active`, `created_at`, `updated_at`, `last_login_at`.
2. **`projects`** *(modified)*: add nullable `owner_user_id` (`String(36)`, FK `users.id` `ON DELETE SET NULL`, indexed).
3. **`documents`** *(modified)*: add nullable `owner_user_id` (`String(36)`, FK `users.id` `ON DELETE SET NULL`, indexed).
4. **`project_memberships`** *(new)*: `id`, `project_id` (`FK projects.id ON DELETE CASCADE`), `user_id` (`FK users.id ON DELETE CASCADE`), `membership_role` (`REVIEWER` | `CONTRIBUTOR`), `created_at`, unique constraint `uq_project_memberships_project_user(project_id, user_id)`.

---

## 4. Role & Permission Matrix

| Capability | ADMIN | ENGINEER | REVIEWER |
| :--- | :---: | :---: | :---: |
| Manage users (`POST/GET/PATCH /api/v1/users`) | Yes | No (403) | No (403) |
| Transfer project/document ownership | Yes | No (403) | No (403) |
| Create project (`POST /projects`) | Yes | Yes | No (403) |
| View/list projects | All projects | Owned or member projects | Assigned member projects only |
| Update/delete project | All projects | Owned projects only | No (403) |
| Manage project members (`POST/GET/DELETE /projects/{id}/members`) | All projects | Owned projects only | No (403) |
| Upload/process/extract/validate/delete document | All | Own documents / owned projects | Read-only on assigned projects (no upload/delete) |
| View pages, tables, entities, validations, reports | All | Own documents / owned projects | Assigned project documents only |
| Review/update observation status (`PATCH .../review`) | All | Own documents / owned projects | Assigned project documents only |
| Read standards register (`GET /standards*`) | Yes | Yes | Yes |
| Register/edit unverified standards (`POST/PATCH /standards`) | Yes | Yes | No (403) |
| Verify/deprecate standards (`POST /verify`, `/deprecate`) | Yes (+ optional admin gate) | No (403) | No (403) |

---

## 5. Legacy Data Treatment & Risks
- Existing `projects` and `documents` rows created prior to Phase F will have `owner_user_id = NULL`.
- **Policy:** Never auto-assign legacy rows to arbitrary users, never delete them, and never expose `owner_user_id IS NULL` records to ordinary `ENGINEER` or `REVIEWER` users. Only `ADMIN` users can access unassigned legacy records (and optionally reassign them).
- **403 vs 404 Policy:** Return `403 Forbidden` when an authenticated user requests a valid resource ID they lack permission to access (or `404 Not Found` only when the resource genuinely does not exist), without leaking resource titles, filenames, or owner details in error responses.

---

## 6. Existing Tests Requiring Authentication Fixture Updates
Existing API tests that call protected endpoints via `TestClient` without an `Authorization: Bearer ...` header (e.g., `test_api.py`, `test_documents_stage2.py`, `test_ocr.py`, `test_p0_hardening.py`, `test_projects.py`, `test_stage3_extraction.py`, `test_stage4_validation.py`, `test_stage5_observations.py`, `test_stage6_reports.py`, `test_standards_registry.py`, `test_compliance_engine.py`, `test_phase_c_audit.py`, `test_phase_d_confidence.py`, `test_phase_d_e2e.py`) will need authenticated test client headers or a shared auth helper / dependency override in tests once endpoints are protected.

---

## 7. Required Dependencies & Migration Design
- **Dependencies (`backend/requirements.txt`):**
  - `pwdlib[argon2]>=0.2.1,<0.4` (Argon2id password hashing + constant-time verification)
  - `PyJWT>=2.9.0,<3.0` (HS256 signed JWT access tokens)
- **Migration `0005_phase_f_authentication_rbac`:**
  - `down_revision = "0004_phase_d_layout_metadata"`
  - Creates `users` and `project_memberships` tables.
  - Adds nullable `owner_user_id` (`FK users.id ON DELETE SET NULL`, indexed) to `projects` and `documents` via `batch_alter_table` for SQLite/PostgreSQL compatibility.
  - Preserves all existing records with `owner_user_id = NULL`.
