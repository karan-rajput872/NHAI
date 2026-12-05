# Phase L — Baseline Audit

## 1. Verified Working
- **Render Backend (`https://dpr-intelligence-api.onrender.com`):**
  - `GET /api/v1/health` returned `200 OK`: `{"status":"ok","database":"ok","service":"DPR Intelligence API","version":"0.2.0","environment":"production",...}`.
  - PostgreSQL connectivity on Render is live and healthy.
  - `/openapi.json` exposes all Phase A–J routes (`/auth/login`, `/auth/me`, `/projects`, `/documents`, `/projects/{project_id}/documents`, `/projects/{project_id}/validate`, `/reviews`, `/risks`, `/reports/risk-register`, `/admin/storage/health`).
  - CORS preflight `OPTIONS /api/v1/projects` from `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` returned `200 OK`.
- **Local Backend & Frontend Baselines (from Phase K):**
  - Backend: `142 passed, 2 skipped, 0 failed` (`pytest -v -rs`), Alembic head `0009_phase_j_engineering_intelligence`.
  - Frontend: `4 passed, 0 failed` (`tests/apiUtils.test.mjs`), `tsc -b && vite build` passed (`0` errors).

## 2. Verified Broken / Mismatched
- **Render Deployment Lag:** `GET https://dpr-intelligence-api.onrender.com/api/v1/health/ready` returned `404` on live probe (2026-12-05), confirming Render has not yet deployed the latest Phase K commit (`1c16858` + uncommitted Phase K/L work).
- **Vercel Deployment Protection:** Unauthenticated `Invoke-WebRequest` to `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app/dashboard` returned a 604 KB Vercel auth/protection HTML page rather than the Vite bundle.
- **Frontend-Backend Contract Mismatches in Repository:**
  - `frontend/src/services/projectService.ts` expected `GET /api/v1/projects` to return `ProjectSummary[]`, whereas the backend returns `ProjectListResponse` (`{ items: ProjectResponse[], total_records, ... }`).
  - `projectService.ts` sent `CreateProjectRequest` (`nh_number`, `state`, `consultant_name`, `length_km`) directly to `POST /api/v1/projects`, whereas the backend expects `ProjectCreate` (`name`, `highway_number`, `location`, `description`, `project_metadata`).
  - `frontend/src/services/documentService.ts` had `PROJECT_DOCUMENTS_API_AVAILABLE` gated behind `VITE_ENABLE_PROJECT_DOCUMENTS_API === 'true'` and targeted `POST /projects/{id}/documents` instead of `POST /documents` with `project_id` form field.
  - `frontend/src/context/DprSessionContext.tsx` did not restore `/auth/me` on load, and `frontend/src/pages/OverviewPage.tsx` hardcoded `"Temporary Session Workspace (In-Memory — not persisted)"` and `"Pending API"` on validation findings.

## 3. Requires External Dashboard Access / Approval
- Redeploying Render & Vercel after committing/pushing Phase K + Phase L changes.
- Configuring Render Persistent Disk (free tier lacks persistent disk) or external object storage.
- Verifying live authenticated browser workflow on the deployed Vercel URL.
