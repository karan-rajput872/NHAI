# Phase K & L — Existing Functionality Preservation & Regression Report

| Subsystem | Implementation & Routes | Tests Executed | Result | Regression Risk | Known Limitation |
|---|---|---|---|---|---|
| Project Management | `backend/app/api/routes/projects.py`, `project_service.py` | `test_projects.py`, `test_authorization.py` | PASSED | Low | None |
| Document Management & Storage | `routes/documents.py`, `document_service.py`, `storage_service.py`, `storage_lifecycle_service.py`, `storage_journal.py` | `test_documents_stage2.py`, `test_storage_*.py`, `test_phase_k_*.py` | PASSED | Low | Render Free tier lacks Persistent Disk; process-local lock |
| Extraction & Evidence | `document_processing/`, `extraction/`, `routes/extraction.py` | `test_extraction.py`, `test_stage3_extraction.py`, `test_phase_d_*.py`, `test_ocr.py` | PASSED (1 skipped) | Low | Real Tesseract binary absent on host |
| Standards Registry | `routes/standards.py`, `standards_service.py` | `test_standards_registry.py`, `test_compliance_engine.py`, `test_phase_c_audit.py` | PASSED | Low | Standards verification requires admin gate |
| Deterministic Validation Engine | `backend/app/validation/` (16 rules, `RuleRegistry`) | `test_stage4_validation.py`, `test_phase_h_rules.py`, `test_phase_h_cross_document_and_api.py` | PASSED | Low | None |
| Human Reviews & Decisions | `routes/reviews.py`, `review_service.py`, `finding_review.py` | `test_phase_i_review_workflow.py`, `test_phase_i_authorization.py`, `test_phase_i_residual_hardening.py` | PASSED | Low | None |
| Risk Engine, Correlation & Trends | `routes/risks.py`, `risk_*_service.py`, `risk_intelligence.py` | `test_phase_j_*.py` | PASSED | Low | Provisional weights (`1.0.0-provisional`) |
| Analytics & Reporting | `risk_analytics_service.py`, `executive_report_service.py`, `reports/` | `test_stage6_reports.py`, `test_phase_j_reports_and_ai.py`, `test_phase_j_correlation_analytics_trends.py` | PASSED | Low | None |
| Optional AI Explanations | `risk_explanation_service.py` | `test_phase_j_reports_and_ai.py` | PASSED | Low | No external AI key configured; deterministic fallback active |
