# DPR Intelligence — Master Recovery Root-Cause Report

- **Executive Verdict:** `VERIFIED` (Local) / `BLOCKED` (Live Render Redeploy Pending)
- **Initial Condition:** Deployed Render (`78` OpenAPI paths) lacked `/api/v1/auth/guest`, `/api/v1/admin/diagnostics`, `/api/v1/health/live`, `/api/v1/health/ready`; `ExtractionExplorerPage` was gated by `EXTRACTION_API_AVAILABLE=false`; `CrossDocumentComparisonPage` was a static placeholder.
- **Root Causes:**
  1. Render deployment drift (`78` vs `84` local OpenAPI paths after adding `/projects/{id}/extraction` & `/projects/{id}/extract`).
  2. `DprSessionContext.tsx` swallowed `createGuestSession()` failures without `authError`/`retryGuestSession`.
  3. `RiskIntelligencePage.tsx` fired requests with `projectId === 'default'` before `currentUser` initialized.
  4. `extractionService.ts` threw `501 PendingBackendEndpointError` instead of calling `/projects/{id}/extraction`.
  5. `CrossDocumentComparisonPage.tsx` was not wired to `/projects/{id}/validations` & `/projects/{id}/validate`.
- **Files Inspected / Modified:** `backend/app/schemas/extraction.py`, `backend/app/api/routes/projects.py`, `backend/tests/test_guest_workspace.py`, `frontend/src/services/extractionService.ts`, `frontend/src/pages/ExtractionExplorerPage.tsx`, `frontend/src/pages/CrossDocumentComparisonPage.tsx`, `frontend/src/context/DprSessionContext.tsx`, `frontend/src/pages/OverviewPage.tsx`, `frontend/src/pages/RiskIntelligencePage.tsx`.
- **Tests Performed:** `pytest -v -rs` (`146 passed, 2 skipped, 0 failed`), `apiUtils.test.mjs` (`7 passed`), `npm run build` (`0` errors).
