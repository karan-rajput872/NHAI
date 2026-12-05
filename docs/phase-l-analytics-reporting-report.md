# Phase L — Analytics & Reporting E2E Report
- **Verified in `test_phase_l_e2e.py`, `test_phase_j_reports_and_ai.py`, `test_stage6_reports.py`:**
  - `GET /api/v1/projects/{id}/executive-summary` -> `200` with `documents_assessed`, `risk_model_version`, and provisional `disclaimer`.
  - `GET /api/v1/projects/{id}/reports/risk-register?format=json|xlsx|pdf` -> `200` valid JSON, sanitized `openpyxl` workbook (`Executive Summary` + `Risk Register`), and `%PDF-` document.
