# DPR SENTRY — Cross-Document Comparison Report
`CrossDocumentComparisonPage.tsx` integrates with `GET /api/v1/projects/{project_id}/validations` and `POST /api/v1/projects/{project_id}/validate` (preserving `CONFIDENT_MATCH`, `POSSIBLE_MATCH`, `AMBIGUOUS_MATCH`, `NO_MATCH` in `test_stage4_validation.py` and `test_projects.py`). Live verification is `BLOCKED` until Render deploys `aba7284`.
