# Phase L — Frontend / Backend API Contract Audit

| Feature | Frontend Expectation (Before Phase L) | Actual Backend Contract (`openapi.json`) | Required Correction |
|---|---|---|---|
| Health | `GET /api/v1/health` -> `HealthStatus` | `GET /api/v1/health` -> `{"status","database","service","version","environment","timestamp"}` | Matches; add HTML/non-JSON guard & `classifyApiHealthState` |
| Authentication | `POST /api/v1/auth/login` -> `TokenResponse` | `POST /api/v1/auth/login` (`LoginRequest`) -> `TokenResponse` | Matches; wire into `DprSessionContext` |
| Current user | `GET /api/v1/auth/me` -> `AuthUser` | `GET /api/v1/auth/me` -> `UserResponse` | Restore on mount in `DprSessionContext` when token exists |
| Projects list | `GET /api/v1/projects` -> `ProjectSummary[]` | `GET /api/v1/projects` -> `ProjectListResponse` (`{ items: ProjectResponse[], total_records, ... }`) | Map `response.items` to `ProjectSummary[]` in `projectService.ts` |
| Project creation | `POST /api/v1/projects` (`CreateProjectRequest`) | `POST /api/v1/projects` (`ProjectCreate`: `name`, `description`, `location`, `highway_number`, `project_metadata`) | Map `CreateProjectRequest` -> `ProjectCreate` & `ProjectResponse` -> `DPRProject` |
| Project details | `GET /api/v1/projects/{id}` -> `DPRProject` | `GET /api/v1/projects/{id}` -> `ProjectResponse` | Map `ProjectResponse` -> `DPRProject` |
| Document upload | `POST /api/v1/projects/{id}/documents` | `POST /api/v1/documents` (`file`, `document_type`, `project_id` form fields) | Update `documentService.ts` / `api.ts` to use `POST /api/v1/documents` with auth headers |
| Document listing | `GET /api/v1/projects/{id}/documents` -> `DocumentSummary[]` | `GET /api/v1/projects/{id}/documents` -> `ProjectDocumentsListResponse` (`{ project_id, items, total_records }`) | Enable by default and map `response.items` |
| Validation | Pending placeholder | `POST /api/v1/projects/{id}/validate`, `GET /api/v1/projects/{id}/validations/summary` | Connect summary & findings count on `OverviewPage` |
| Risk assessment | Connected in Phase K (`riskService.ts`) | `POST /api/v1/projects/{id}/risks/assess`, `GET /api/v1/projects/{id}/risks` | Matches backend OpenAPI |
| Reviews | `FindingReview` routes | `GET/POST /api/v1/projects/{id}/reviews`, `/reviews/summary` | Matches backend OpenAPI |
| Reports | `GET /api/v1/projects/{id}/reports/risk-register?format=json\|xlsx\|pdf` | `GET /api/v1/projects/{id}/reports/risk-register` & `GET /api/v1/reports/...` | Matches backend OpenAPI |
