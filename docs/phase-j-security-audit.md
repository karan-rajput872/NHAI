# Phase J — Security & Access Control Audit

## 1. Authentication & Project-Scoped Authorization
- All Phase J endpoints in `backend/app/api/routes/risks.py` depend on `get_current_active_user` (unauthenticated requests return `401`).
- Every project-scoped and resource-scoped endpoint enforces `require_project_access(db, current_user, project_id, write=...)`:
  - Read endpoints (`GET /projects/{project_id}/risks*`, `GET /risks/{risk_id}*`, `GET /projects/{project_id}/risk-correlations*`, `GET /projects/{project_id}/analytics/*`, `GET /projects/{project_id}/risk-trends`, `GET /projects/{project_id}/executive-summary`, `GET /projects/{project_id}/reports/risk-register`) require project access with `write=False`.
  - Mutating endpoints (`POST /projects/{project_id}/risks/assess`, `POST /projects/{project_id}/risks`, `PATCH /risks/{risk_id}`, `POST /risks/{risk_id}/actions`, `POST /risks/{risk_id}/override-priority`, `POST /risks/{risk_id}/assign`, `POST /projects/{project_id}/risks/correlate`, `POST /risks/{risk_id}/explanations`, `POST /explanations/{explanation_id}/review`) require `write=True`.
- Cross-project IDOR is blocked at the route and service layers (`403` for non-members/outsiders, `404` for mismatched project/group IDs). Verified in `tests/test_phase_j_reports_and_ai.py`.

## 2. Role Boundaries & Immutability
- `VIEWER` role is blocked from mutating risks (`403`) and from approving/rejecting risk explanations (`RiskPermissionError` -> `403`).
- `RiskAssessmentRecord`, `RiskActionRecord`, and `RiskTrendEventRecord` are append-only at both the ORM layer (`before_update` listeners in `backend/app/models/risk_intelligence.py`) and the SQLite database layer (`BEFORE UPDATE` / `BEFORE DELETE` triggers in `0009_phase_j_engineering_intelligence.py`).

## 3. Injection & Export Hardening
- **Excel Formula Injection:** `export_risk_register_bytes()` in `backend/app/services/executive_report_service.py` applies `sanitize_excel_cell()` from `app/reports/excel_renderer.py` to every cell in both the `Executive Summary` and `Risk Register` worksheets. Verified with `=CMD('calc') Project` -> `'=CMD('calc') Project`.
- **Prompt Injection Sanitization:** `sanitize_untrusted_text()` in `backend/app/services/risk_explanation_service.py` strips control characters and redacts instruction-override patterns (`ignore previous instructions`, `system prompt:`, `<script>`, etc.) from DPR snippets before building `structured_context`.
- **Download Filename Safety:** `sanitize_download_stem(project.name)` prevents header/path injection in `Content-Disposition`.
- **AI Safety:** External AI is optional and disabled by default (`deterministic_fallback`, `is_ai_generated=False`). All generated explanations start in `PENDING_APPROVAL` and require human review (`APPROVED`/`REJECTED`).
