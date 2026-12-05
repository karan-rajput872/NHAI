# Phase L — Project Lifecycle E2E Report
- **Verified in `backend/tests/test_phase_l_e2e.py` & `test_projects.py`:**
  - `POST /api/v1/projects` -> `201` with owner isolation.
  - `GET /api/v1/projects` -> `200` `ProjectListResponse.items` containing created project.
  - Cross-user `GET /api/v1/projects/{id}` -> `403` for non-member.
- **Frontend:** `projectService.ts` maps `CreateProjectRequest` -> `ProjectCreate` and `ProjectListResponse.items` -> `ProjectSummary[]`.
