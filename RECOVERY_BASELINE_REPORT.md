# DPR SENTRY — Emergency Recovery Baseline Report

**Captured:** 2026-12-06T20:11+05:30  
**Repository:** `https://github.com/karan-rajput872/NHAI` (`main @ a0b37aa`)  
**Local Project:** `C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence`

---

## 1. Git & Working Tree Baseline
- **Branch & HEAD:** `main @ a0b37aa` (`Enable Demo/Guest mode, persisted document upload/download, Supabase S3 adapter, and qualification reports`)
- **Uncommitted Local Files (`git status --short`):**
  - `M frontend/tsconfig.app.tsbuildinfo`
  - `?? backend/direct_uvicorn_test.py`

## 2. Live Deployment Baseline (Read-Only Probe)
- **Vercel Frontend (`https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app/dashboard`):**
  - Head probe returned `HTTP 302` (`vercel.com/sso-api` deployment protection redirect for unauthenticated CLI requests).
- **Render Backend (`https://dpr-intelligence-api.onrender.com`):**
  - `GET /api/v1/health` -> `HTTP 200 OK` (`{"status":"ok","database":"ok","service":"DPR Intelligence API","version":"0.2.0","environment":"production"}`, `access-control-allow-origin: https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`).
  - `GET /openapi.json` -> **`78` paths** (stale build; local has **`98` paths**).
  - `POST /api/v1/auth/guest` -> **`HTTP 404 Not Found`** (`{"detail":"Not Found"}`).
  - Missing on Render: `/api/v1/auth/guest`, `/api/v1/auth/register`, `/api/v1/auth/google`, `/api/v1/auth/refresh`, `/api/v1/auth/logout`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/admin/diagnostics`, `/api/v1/documents/{document_id}/download`, `/api/v1/projects/{project_id}/extract`, `/api/v1/projects/{project_id}/extraction`.

## 3. Root Cause of Observed Website Failure
1. Vercel deployed `a0b37aa` (Demo/Guest mode calling `POST /api/v1/auth/guest` after `GET /api/v1/health`).
2. `AppLayout.tsx` displays `LoadingState` (`Initializing isolated guest demo workspace...`) while waiting on health + guest session initialization.
3. Render is still running an older `78`-path deployment where `POST /api/v1/auth/guest` does not exist (`404 Not Found`), causing `AppLayout.tsx` to transition into `<ErrorState title="Demo Workspace Unavailable" message="Not Found" />`.

## 4. Local Database, Migration & Storage Baseline
- **Local Alembic Head:** `0010_phase_n_full_authentication (head)`
- **Local Storage Backend:** `DOCUMENT_STORAGE_BACKEND=local` (`valid: true` via `config_check`).
- **Supabase S3:** Implemented in `object_storage_service.py` (`boto3`); live credentials previously failed with `SignatureDoesNotMatch — HTTP 403` and are not active locally.
