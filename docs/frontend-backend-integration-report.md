# Frontend-Backend Integration Report

- **Auth & Profile:** `authService.ts` -> `POST /api/v1/auth/login`, `GET /api/v1/auth/me` (restored on refresh in `DprSessionContext.tsx`).
- **Projects:** `projectService.ts` -> `GET /api/v1/projects` (`ProjectListResponse.items`), `POST /api/v1/projects` (`ProjectCreate`), `GET /api/v1/projects/{id}`.
- **Documents:** `documentService.ts` -> `POST /api/v1/documents` (`mapVolumeTypeToBackendDocumentType`), `GET /api/v1/projects/{id}/documents` (`ProjectDocumentsListResponse.items`).
- **Risk Intelligence & Admin Diagnostics:** `riskService.ts` -> `/projects/{id}/risks*`, `/analytics/*`, `/risk-trends`, `/executive-summary`, `/reports/risk-register`, `/admin/diagnostics`.
- **Verification:** `node --experimental-strip-types --test tests/apiUtils.test.mjs` (`5 passed`), `tsc -b && vite build` (`0` errors), and `backend/tests/test_phase_l_e2e.py` (`1 passed`).
