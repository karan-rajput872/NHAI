# Phase F — Authentication, JWT Security & RBAC Implementation Report

## 1. Architecture Overview
Phase F introduces backend-first authentication, Argon2id password hashing, signed HS256 JWT access tokens, Role-Based Access Control (`ADMIN`, `ENGINEER`, `REVIEWER`), explicit project memberships, and resource-level ownership enforcement across all `/api/v1` endpoints while preserving all Phase A–E functionality.

## 2. Authentication Flow & Password Hashing
- **Password Hashing (`backend/app/core/security.py`):** Uses `pwdlib[argon2]` (`PasswordHash.recommended()`, Argon2id salted hashing + constant-time verification). Enforces 8–128 character policy; never logs or returns plaintext passwords or hashes.
- **JWT Tokens (`backend/app/core/security.py`):** Uses `PyJWT` (`HS256` explicit algorithm whitelist). Tokens include `sub` (user UUID), `iat`, `exp` (configurable `ACCESS_TOKEN_EXPIRE_MINUTES`, default `30`), and `jti`.
  - Production (`APP_ENV=production`) requires `JWT_SECRET_KEY` >= 32 characters and rejects weak placeholders.
  - Missing, malformed, expired, invalid-signature, `alg=none`, nonexistent-user, or inactive-user tokens return `401 Unauthorized` with `WWW-Authenticate: Bearer`.

## 3. Role Definitions & Permission Matrix
Implemented centrally in `backend/app/core/auth.py` and `backend/app/core/authorization.py`:
- **`ADMIN`:** Full user administration (`/api/v1/users`), ownership transfer (`/api/v1/projects/{id}/transfer-ownership`), standards verification/deprecation, and global access including unassigned legacy records (`owner_user_id IS NULL`).
- **`ENGINEER`:** Create projects (`owner_user_id = current_user.id`), upload/process/extract/validate/delete own documents & owned projects, manage project memberships on owned projects, register/edit unverified standards.
- **`REVIEWER`:** Read-only access to projects/documents explicitly assigned via `project_memberships`, observation review (`PATCH /observations/{id}/review`) on assigned projects, and report downloads; cannot create/delete projects or documents, manage users, or access unassigned projects.

## 4. Ownership & Legacy Data Treatment
- `projects.owner_user_id` and `documents.owner_user_id` (`String(36)`, `FK users.id ON DELETE SET NULL`, indexed) track resource ownership.
- `project_memberships` (`project_id`, `user_id`, `membership_role`, unique `(project_id, user_id)`) grants explicit scoped access to reviewers/collaborators.
- **Legacy Records (`owner_user_id IS NULL`):** Preserved without modification and restricted strictly to `ADMIN` users until explicitly reassigned.

## 5. API Endpoints Added
- `POST /api/v1/auth/login` — Email/password login returning Bearer JWT + safe `UserResponse`.
- `GET /api/v1/auth/me` — Authenticated user profile.
- `POST /api/v1/users`, `GET /api/v1/users`, `GET /api/v1/users/{user_id}`, `PATCH /api/v1/users/{user_id}` — `ADMIN`-only user provisioning, listing, inspection, and role/status updates.
- `GET/POST /api/v1/projects/{project_id}/members`, `DELETE /api/v1/projects/{project_id}/members/{user_id}` — Owner `ENGINEER` or `ADMIN` membership management.
- `POST /api/v1/projects/{project_id}/transfer-ownership` — `ADMIN`-only ownership reassignment.

## 6. Safe Initial Administrator Provisioning
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.core.auth_cli create-admin
```
Prompts interactively via `getpass`, confirms password, refuses duplicate emails or accidental additional admins unless `--allow-additional` is passed, and verifies `users` table exists.

## 7. Alembic Migration (`0005_phase_f_authentication_rbac`)
- Revises `0004_phase_d_layout_metadata`.
- Creates `users` and `project_memberships`, adds nullable `owner_user_id` FKs/indexes to `projects` and `documents` via `batch_alter_table`, and preserves all historical records intact.

## 8. Test Results
- **Command:** `cd backend; .\.venv\Scripts\python.exe -m pytest -v -rs`
- **Result:** **`103 passed, 2 skipped, 0 failed, 1 warning in 39.78s`**
  - Skipped (2): `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` (`tesseract.exe` unavailable) and `test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d` (`TEST_POSTGRES_URL` not configured).
  - Warning (1): External `StarletteDeprecationWarning` in `fastapi/testclient.py:1`.

## 9. Known Limitations & Future Work
- Live PostgreSQL execution of `0005` remains pending until `TEST_POSTGRES_URL` is configured.
- Future work: refresh-token rotation, server-side token revocation/denylist, and frontend login/RBAC UI integration.
