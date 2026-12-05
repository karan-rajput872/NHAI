# DPR Intelligence — API Contract Comparison

## 1. Local vs. Live Render OpenAPI (`2026-12-05T20:18:47Z`)
- **Local OpenAPI (`main` + local fixes):** `82` paths (`has_guest: True`).
- **Live Render OpenAPI (`https://dpr-intelligence-api.onrender.com/openapi.json`):** `78` paths (`has_guest: False`).
- **Missing in Production (`4` paths):**
  1. `/api/v1/admin/diagnostics` (`GET`, `ADMIN` only)
  2. `/api/v1/auth/guest` (`POST`, rate-limited guest session provisioning)
  3. `/api/v1/health/live` (`GET`, liveness probe)
  4. `/api/v1/health/ready` (`GET`, readiness probe)
- **Live Health Probes:**
  - `GET /api/v1/health` -> `200` (`{"status":"ok","database":"ok","service":"DPR Intelligence API","version":"0.2.0","environment":"production"}`)
  - `GET /api/v1/health/ready` -> `404`
  - `GET /api/v1/health/live` -> `404`
- **Conclusion:** Live Render backend is running an older Phase J build; redeploying Render from `main` resolves all 4 missing routes.
