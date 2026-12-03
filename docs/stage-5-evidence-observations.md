# Stage 5: Evidence-Backed Engineering Observations & Severity Classification

**Project:** DPR Intelligence — NHAI Innovation Hackathon 8.0  
**Scope:** Converts actionable Stage 4 validation results (`FAIL`, `REVIEW_REQUIRED`) into evidence-backed review observations with triage severity, corrective action prompts, and a human officer review workflow.

---

## 1. Observation Architecture
Located in `backend/app/observations/`:
- `base.py`: `EvidenceCandidate`, `SeverityClassification`, `ObservationCandidate`.
- `severity_classifier.py`: Deterministic triage policy (`Policy v1.0.0`).
- `templates.py`: Rule-specific suggested corrective action templates.
- `evidence_builder.py`: Links real `ExtractedEntityRecord` and `DocumentRecord` metadata without fabricating pages/tables.
- `observation_factory.py`: Maps `FAIL` and `REVIEW_REQUIRED` results into observations (skipping `PASS`, `NOT_EVALUATED`, `ERROR`).
- `observation_service.py`: Idempotent generation (preserving reviewed decisions), filtering, pagination, and review state-machine enforcement.

## 2. Data & Evidence Schema
- **`review_observations`**: `id`, `document_id` (FK `ON DELETE CASCADE`), `validation_result_id` (FK `ON DELETE SET NULL`), `observation_code`, `title`, `description`, `observation_category`, `severity`, `observation_status`, `suggested_action`, `technical_basis`, `confidence`, `rule_id`, `rule_version`, `created_at`, `updated_at`, `reviewed_at`, `reviewer_comment`, `resolution_note`, `attributes` (JSON including `review_history`).
- **`observation_evidences`**: `id`, `observation_id` (FK `ON DELETE CASCADE`), `validation_result_id`, `source_entity_id`, `document_id`, `document_name`, `page_number`, `source_table_id`, `source_row_index`, `evidence_type`, `field_name`, `raw_value`, `normalized_value`, `normalized_unit`, `source_text`, `extraction_method`, `extraction_confidence`, `evidence_role` (`EXPECTED`, `OBSERVED`, `SUPPORTING`, `CONTRADICTING`, `REQUIREMENT`).

## 3. Severity Policy (`v1.0.0`)
Severity is a **triage aid**, not an official engineering decision:
- **`CRITICAL`**: Assigned only when an explicit standard requirement (`VAL-REQ-001`) fails with complete evidence.
- **`MAJOR`**: Confirmed deterministic discrepancy (`FAIL`) on known rules (`VAL-CH-001/002`, `VAL-GEO-001`, `VAL-PAV-001`, `VAL-STR-001`, `VAL-BOQ-001/002`, `VAL-COST-001`) with complete evidence.
- **`MINOR`**: `FAIL` with incomplete evidence, or `REVIEW_REQUIRED` on BOQ completeness/arithmetic (`VAL-BOQ-001/002`).
- **`ADVISORY`**: Ambiguous/unlabelled `REVIEW_REQUIRED` findings or unmapped rules.

## 4. Human Review Workflow
Supported statuses: `PENDING_REVIEW`, `ACCEPTED`, `REJECTED`, `NEEDS_CLARIFICATION`, `RESOLVED`.
Allowed transitions:
- `PENDING_REVIEW` → `ACCEPTED` | `REJECTED` | `NEEDS_CLARIFICATION`
- `NEEDS_CLARIFICATION` → `ACCEPTED` | `REJECTED`
- `ACCEPTED` → `RESOLVED` | `NEEDS_CLARIFICATION`
- `RESOLVED` requires a non-empty `resolution_note`; `REJECTED` and `NEEDS_CLARIFICATION` require `reviewer_comment`. Invalid transitions return `409 Conflict`.

## 5. API Documentation (For Frontend Integration)

- `POST /api/v1/documents/{document_id}/observations/generate` — Idempotent generation (preserves already-reviewed observations).
- `GET /api/v1/documents/{document_id}/observations?page=1&page_size=25&severity=MAJOR&observation_status=PENDING_REVIEW`
- `GET /api/v1/documents/{document_id}/observations/summary`
- `GET /api/v1/documents/{document_id}/observations/{observation_id}` (includes `evidences`)
- `GET /api/v1/documents/{document_id}/observations/{observation_id}/evidence`
- `PATCH /api/v1/documents/{document_id}/observations/{observation_id}/review`
  ```json
  {
    "target_status": "RESOLVED",
    "reviewer_comment": "Verified against Vol II.",
    "resolution_note": "Corrigendum issued updating DBM thickness."
  }
  ```

## 6. Human Decision-Making Safeguards
- Automated observations never modify original DPR documents or claim corrective actions were executed.
- Authentication/RBAC is not yet implemented, so no fake `reviewed_by` identity is fabricated.
- Re-running observation generation never silently overwrites human-reviewed (`!= PENDING_REVIEW`) observations.
