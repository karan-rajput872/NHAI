# Phase H — Evidence Traceability & Confidence Policy

## 1. Source Reference & Trace Extensions
- `build_source_reference()` (`backend/app/validation/base.py`) now preserves:
  - `entity_id`, `document_id`, `page_number`, `source_table_id`, `source_row_index`
  - `field_name`, `raw_value`, `normalized_value`
  - `original_unit` (from `attributes["original_unit"]` / `attributes["unit"]` / `normalized_unit`)
  - `normalized_unit`
  - `extraction_method`
  - `confidence`
  - `source_text`
- `build_evaluation_trace()` preserves these fields inside `attributes["evaluation_trace"]["inputs_used"]` alongside `rule_version`, `domain`, `applicability_status`, `source_verification_status`, and `source_snapshot`.
- `SourceReference` schema (`backend/app/schemas/validation.py`) exposes `original_unit`, `extraction_method`, and `confidence` as optional backward-compatible fields.

## 2. Confidence-Aware Evaluation
- `RuleRegistry.run_all()` continues to enforce `assess_finding_confidence()` (`backend/app/validation/confidence_policy.py`) using `Settings.validation_min_entity_confidence` (`0.65`) and `UNCERTAIN_STATUSES = {"ambiguous", "partial", "needs_ocr", "error"}`.
- All 7 new Phase H rules pass `source_entity_ids` to `ValidationFindingCandidate`, ensuring low-confidence OCR or uncertain extractions automatically downgrade `FAIL` to `REVIEW_REQUIRED` with `confidence_assessment` attached in `attributes`.

## 3. Status Semantics Preserved
- `PASS`, `FAIL`, `REVIEW_REQUIRED`, `NOT_EVALUATED`, `ERROR` remain unchanged.
