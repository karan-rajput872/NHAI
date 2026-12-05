# Phase L — Root-Cause Analysis of `API Offline` & `Unexpected token '<'`

## 1. Observed Symptoms on Deployed Dashboard
- `API Offline` / `Backend API is unreachable`
- `Unexpected token '<', "<!doctype "... is not valid JSON`
- `Temporary Session (In-Memory)` / `Not persisted`
- `GET /api/v1/projects is not yet implemented on the backend.`

## 2. Exact Root Causes
1. **HTML parsed as JSON (`Unexpected token '<', "<!doctype "...`):**
   - In the deployed Vercel bundle (built before Phase K's `apiUtils.ts` fix or without `VITE_API_BASE_URL` baked in at build time), `API_BASE_URL` resolved to `'/api/v1'` on the Vercel origin.
   - `frontend/vercel.json` rewrites `/(.*)` to `/index.html`, so `GET /api/v1/health` returned HTTP `200` with `Content-Type: text/html` (`<!doctype html>...`).
   - `requestJson()` called `response.json()` unconditionally without inspecting `content-type` or HTML prefixes, throwing `SyntaxError: Unexpected token '<'`.
2. **Misleading `API Offline` Classification:**
   - `DprSessionContext.tsx` treated any `fetchHealth` error (including `<!doctype` HTML responses, `401` on protected endpoints, or `503` readiness errors) as `backendOnline = false` (`API Offline`).
3. **False `"GET /api/v1/projects is not yet implemented"` & `"Temporary Session"` Labels:**
   - `ProjectsPage.tsx` / `OverviewPage.tsx` displayed `PendingBackendEndpointError` whenever `PROJECTS_API_AVAILABLE` was `false` or a `404` occurred, and `OverviewPage.tsx` hardcoded `"Temporary Session Workspace (In-Memory — not persisted)"` for `activeProjectId === 'default'` even when connected to a persistent backend.
4. **Render Cold-Start Latency:**
   - Render Free tier spins down after inactivity (~50s+ cold start), which can trigger transient timeouts on the initial `/health` probe.

## 3. Remediations Applied (Phase K + Phase L)
- `apiUtils.ts` / `api.ts`: `resolveApiBaseUrl()` normalizes trailing slashes and `/api/v1`; `parseJsonResponse()` inspects `content-type` and HTML prefixes before `JSON.parse`; `classifyApiHealthState()` separates `healthy`, `unauthorized` (`401`), `not_ready` (`503`), `invalid_response` (HTML), `server_error` (`5xx`), and `unreachable`.
- `projectService.ts` / `documentService.ts`: Reconciled schemas with actual backend `ProjectListResponse`, `ProjectCreate`, `ProjectDocumentsListResponse`, and `POST /documents`.
- `DprSessionContext.tsx` / `OverviewPage.tsx`: Restores `/auth/me` session on load and displays accurate authenticated/unauthenticated/storage-persistence states.
