# Website Recovery Status

- **Branch & Commit:** `main @ 8174bd2`
- **Preserved Files:** All backend routes, models, Alembic migrations (`0010`), RuleRegistry, extraction, validation, reports, and auth code (`VITE_DEMO_MODE=false` restores sign-in).
- **Tests Verified (`8174bd2`):**
  - Backend: `154 passed, 2 skipped, 0 failed` (`pytest -v -rs`)
  - Frontend: `7 passed, 0 failed` (`tests/apiUtils.test.mjs`)
  - Frontend Build: `tsc -b && vite build` exit `0` (`dist/assets/index-B5ahwW72.js 431.30 kB`, `11.76s`)
  - Local 2-Document NHAI E2E (`uvicorn` + isolated SQLite): Passed (`14` entities, `17` validations, `5` observations, `6` export formats `200 OK`).
- **Live Verification:** Render `/api/v1/health` -> `200 OK`; Render `/openapi.json` -> `78` paths; Render `POST /api/v1/auth/guest` -> `404 Not Found`; Live Chrome UI verification -> `NOT EXECUTED` (Chrome remote debugging `DevToolsActivePort` unavailable).
- **Exact Next Action:** Deploy `main @ 8174bd2` to Render (`pg_dump` backup + `alembic upgrade head` for `0010` + `CORS_ORIGINS` + `DOCUMENT_STORAGE_BACKEND`), then test live Vercel -> Render in Chrome.
