# API Compatibility Report

**Local OpenAPI (`main @ 8174bd2`):** `98` paths (includes `GET /api/v1/documents/{document_id}/download`).  
**Deployed Render OpenAPI (`https://dpr-intelligence-api.onrender.com/openapi.json`):** `78` paths.

| Frontend Function | Method & Path | Local (`98`) | Live Render (`78`) | Status |
|---|---|---|---|---|
| `fetchHealth` | `GET /api/v1/health` | `200 OK` | `200 OK` | Compatible |
| `createGuestSession` | `POST /api/v1/auth/guest` | `200 OK` | **`404 Not Found`** | Render deploy needed |
| `listProjects` / `createProject` | `GET` / `POST /api/v1/projects` | `200` / `201` | Present | Compatible (requires auth) |
| `uploadDocumentWithProgress` | `POST /api/v1/documents` | `201 Created` | Present | Compatible (requires auth) |
| `listProjectDocuments` | `GET /api/v1/projects/{id}/documents` | `200 OK` | Present | Compatible |
| `downloadDocumentBlob` | `GET /api/v1/documents/{id}/download` | `200 OK` | **`404 Not Found`** | Render deploy needed |
| `getProjectExtraction` / `runProjectExtraction` | `GET` / `POST /api/v1/projects/{id}/extract*` | `200 OK` | **`404 Not Found`** | Render deploy needed |
| `CrossDocumentComparisonPage` | `GET` / `POST /api/v1/projects/{id}/validate*` | `200 OK` | Present | Compatible |
| `Observations` / `Review` | `/documents/{id}/observations*`, `/reviews*` | `200 OK` | Present | Compatible |
| `RiskIntelligence` / `Reports` | `/projects/{id}/risks*`, `/reports/*` | `200 OK` | Present | Compatible |
| `AdminDiagnosticsPage` | `GET /api/v1/admin/diagnostics` | `403` (guest) / `200` (admin) | **`404 Not Found`** | Render deploy needed |
