# DPR Intelligence — Guest Workspace Security Report

## 1. Security Model (`VERIFIED` Locally)
- **Guest Identity:** Server-issued via `POST /api/v1/auth/guest` (`uuid.uuid4()`, `email="guest-<uuid>@guest.dpr.local"`, `secrets.token_urlsafe(32)` unguessable password hash, `role="ENGINEER"`).
- **No Shared Universal Guest:** Each visitor/tab receives an independent `UserRecord` and signed JWT stored in `sessionStorage` (`dpr_access_token`).
- **Cross-Guest Isolation (`test_guest_workspace.py`):** Guest B receives `403 Forbidden` on Guest A's project, documents, reviews, and exports, and `[]` on `GET /api/v1/projects`.
- **Admin Protection:** Guests receive `403 Forbidden` on `/api/v1/admin/diagnostics` and `/api/v1/admin/storage/health`.
- **Unauthenticated Protection:** `GET /api/v1/projects` without Bearer JWT still returns `401 Unauthorized`.
- **Database Preservation:** Zero schema changes, zero migrations, zero existing records altered.
