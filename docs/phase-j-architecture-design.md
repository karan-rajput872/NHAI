# Phase J — Stage 2: Architecture Design
## Engineering Intelligence, Risk Prioritization, Cross-Document Correlation, Analytics, Trends & Executive Reporting

**Migration Revision:** `0009_phase_j_engineering_intelligence` (revises `0008_phase_i_residual_hardening`)

---

## 1. Layered Separation of Truth
1. **Extracted Evidence (`ExtractedEntityRecord`):** Untouched raw/normalized extraction.
2. **Deterministic Validation (`ValidationResultRecord`):** Untouched 16-rule `RuleRegistry` outputs.
3. **Human Review (`FindingReviewRecord` / `FindingReviewActionRecord`):** Authoritative Phase I review decisions.
4. **Operational Risk Intelligence (Phase J):** Operational prioritization, correlation, trends, and executive reporting — **explicitly NOT official IRC/MoRTH/NHAI compliance or structural certification**.

---

## 2. Database Schema (`0009_phase_j_engineering_intelligence`)
1. **`project_risks` (`ProjectRiskRecord`):**
   - `id`, `project_id` (`CASCADE`), `finding_review_id` (`SET NULL`), `validation_result_id` (`SET NULL`), `primary_document_id` (`SET NULL`), `risk_fingerprint` (`UniqueConstraint("project_id", "risk_fingerprint")`), `title`, `description`, `risk_category`, `status` (`OPEN`, `UNDER_REVIEW`, `MITIGATION_PLANNED`, `MITIGATION_IN_PROGRESS`, `MONITORING`, `RESOLVED`, `REOPENED`, `CLOSED`), `system_score` (`Float`, nullable), `system_priority` (`CRITICAL`, `HIGH`, `MODERATE`, `LOW`, `UNASSESSED`), `human_priority_override` (nullable), `effective_priority`, `risk_model_version`, `evidence_confidence` (`Float`, nullable), `assigned_to_user_id` (`SET NULL`), `created_by_user_id` (`SET NULL`), `target_due_date`, `mitigation_notes`, `version` (`Integer`, optimistic concurrency), `source_finding_ids` (`JSON`), `source_document_ids` (`JSON`), `source_references` (`JSON`), `first_detected_at`, `last_detected_at`, `last_assessed_at`, `resolved_at`, `closed_at`.
2. **`risk_assessments` (`RiskAssessmentRecord` — immutable assessment history):**
   - `id`, `risk_id` (`CASCADE`), `project_id` (`CASCADE`), `risk_model_version`, `risk_score`, `risk_level`, `severity_score`, `impact_score`, `recurrence_count`, `confidence_score`, `scope_count`, `review_state_at_assessment`, `human_override_at_assessment`, `calculation_explanation` (`JSON`), `source_finding_ids` (`JSON`), `source_document_ids` (`JSON`), `assessed_at`.
3. **`risk_actions` (`RiskActionRecord` — append-only risk lifecycle & override audit):**
   - `id`, `risk_id` (`CASCADE`), `actor_user_id` (`SET NULL`), `action_type` (`CREATED`, `STATUS_CHANGE`, `ASSIGNED`, `REASSIGNED`, `UNASSIGNED`, `PRIORITY_OVERRIDE`, `REASSESSED`), `previous_status`, `new_status`, `previous_priority`, `new_priority`, `previous_assignee_id`, `new_assignee_id`, `justification`, `created_at`.
4. **`risk_correlation_groups` (`RiskCorrelationGroupRecord`):**
   - `id`, `project_id` (`CASCADE`), `correlation_key`, `match_classification` (`CONFIDENT_MATCH`, `POSSIBLE_MATCH`, `AMBIGUOUS_MATCH`, `NO_MATCH`), `algorithm_version`, `confidence`, `matching_dimensions` (`JSON`), `matching_rationale`, `related_risk_ids` (`JSON`), `related_finding_ids` (`JSON`), `source_document_ids` (`JSON`), `first_observed_at`, `last_observed_at`.
5. **`risk_trend_events` (`RiskTrendEventRecord`):**
   - `id`, `project_id` (`CASCADE`), `risk_id` (`SET NULL`), `event_type` (`NEW_RISK`, `PERSISTING_RISK`, `PRIORITY_INCREASED`, `PRIORITY_DECREASED`, `FINDING_DISAPPEARED`, `FINDING_REAPPEARED`, `RISK_RESOLVED`, `RISK_REOPENED`), `risk_model_version`, `previous_level`, `new_level`, `previous_score`, `new_score`, `details` (`JSON`), `recorded_at`.
6. **`risk_explanations` (`RiskExplanationRecord`):**
   - `id`, `risk_id` (`CASCADE`), `project_id` (`CASCADE`), `provider`, `is_ai_generated` (`Boolean`), `approval_status` (`PENDING_APPROVAL`, `APPROVED`, `REJECTED`), `explanation_text`, `structured_context` (`JSON`), `created_by_user_id` (`SET NULL`), `approved_by_user_id` (`SET NULL`), `approval_note`, `created_at`, `reviewed_at`.

---

## 3. Provisional Operational Scoring Policy (`risk_model_version = "1.0.0-provisional"`)
- **Explicitly labeled provisional operational heuristics** (not IRC/MoRTH/NHAI compliance).
- Inputs:
  - `severity_weight` (0–40): `FAIL` = 35, `REVIEW_REQUIRED` = 22, `ERROR` = 18, `PASS`/`NOT_EVALUATED` = 0 (unassessed if no actionable finding).
  - `impact_weight` (0–25): category operational impact (`cost`/`boq` = 22, `structure`/`drainage` = 24, `pavement`/`geometry`/`chainage` = 20, other = 15).
  - `scope_weight` (0–15): `min(15, 5 * len(contributing_document_ids))`.
  - `recurrence_weight` (0–10): `min(10, 5 * max(0, recurrence_count - 1))`.
  - `review_modifier` (0–10): `OPEN`/`REOPENED`/`REQUIRES_CORRECTION` = +10, `UNDER_REVIEW`/`DEFERRED` = +5, `DECISION_RECORDED` = +2, `RESOLVED` = 0.
- `confidence` (`evidence_confidence`) is stored and surfaced **separately** (never lowers severity!).
- Thresholds: `>= 75` -> `CRITICAL`, `>= 55` -> `HIGH`, `>= 30` -> `MODERATE`, `> 0` -> `LOW`, missing/non-actionable -> `UNASSESSED`.

---

## 4. Service & API Modules
- `backend/app/models/risk_intelligence.py`
- `backend/app/schemas/risk.py`
- `backend/app/services/risk_scoring_service.py`
- `backend/app/services/risk_register_service.py`
- `backend/app/services/risk_correlation_service.py`
- `backend/app/services/risk_analytics_service.py`
- `backend/app/services/risk_trend_service.py`
- `backend/app/services/executive_report_service.py`
- `backend/app/services/risk_explanation_service.py`
- `backend/app/api/routes/risks.py`
