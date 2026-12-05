# Phase L — Validation, Review & Risk E2E Report
- **Verified in `test_phase_l_e2e.py`, `test_phase_h_*.py`, `test_phase_i_*.py`, `test_phase_j_*.py`:**
  - `POST /api/v1/projects/{id}/validate` runs the 16 deterministic rules (`RuleRegistry`).
  - Phase I `FindingReviewRecord` workflow preserves human decisions & append-only history (`0008` triggers).
  - `POST /api/v1/projects/{id}/risks/assess` scores risks using `1.0.0-provisional` heuristics with `UNASSESSED` handling and conservative correlation.
