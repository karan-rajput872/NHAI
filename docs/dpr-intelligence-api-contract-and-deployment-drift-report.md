# DPR Intelligence — API Contract & Deployment Drift Report

- **Executive Verdict:** `VERIFIED` (Drift Confirmed)
- **OpenAPI Comparison:**
  - Live Render (`https://dpr-intelligence-api.onrender.com/openapi.json` at `2026-12-05T20:18:47Z`): `78` paths.
  - Local `main` (with new project extraction endpoints): `84` paths (`82` prior to adding `GET /projects/{id}/extraction` & `POST /projects/{id}/extract`).
- **Missing on Live Render (`6` paths):**
  1. `POST /api/v1/auth/guest`
  2. `GET /api/v1/admin/diagnostics`
  3. `GET /api/v1/health/live`
  4. `GET /api/v1/health/ready`
  5. `GET /api/v1/projects/{project_id}/extraction`
  6. `POST /api/v1/projects/{project_id}/extract`
- **Action Required:** User-approved Git commit/push + Render backend redeploy + Vercel frontend redeploy.
