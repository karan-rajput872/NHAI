# Phase H — Cross-Document & Cross-Section Validation

## 1. Architecture
Cross-document validation executes through `run_document_validation()` (`backend/app/validation/validation_service.py`) and `POST /api/v1/projects/{project_id}/validate` (`backend/app/api/routes/projects.py`), loading `ExtractedEntityRecord` rows across all authorized project documents (`compared_document_ids`) in a single batched query.

## 2. Conservative Entity Matching (`backend/app/validation/comparison.py`)
`match_structures_conservatively()` classifies cross-document structure relationships into `MatchClassification`:
- `CONFIDENT_MATCH`: Identical `(entity_subtype, explicit_identifier)` across `>= 2` entries.
- `AMBIGUOUS_MATCH`: Same `explicit_identifier` appearing under multiple subtypes, or `> 2` unlabelled same-subtype entries within `100.0 m`.
- `POSSIBLE_MATCH`: Exactly `2` unlabelled same-subtype entries within `100.0 m` across distinct `(document_id, page_number)` locations.
- `NO_MATCH`: Single occurrence or unlabelled entry without comparable chainage/counterpart.

`POSSIBLE_MATCH` and `AMBIGUOUS_MATCH` emit `REVIEW_REQUIRED` via `VAL-STR-002` rather than silently merging or failing.

## 3. Supported Cross-Document Relationships
- Chainage range vs project length (`VAL-CH-003`)
- Road geometry width composition (`VAL-GEO-002`)
- Pavement layer sum vs total crust thickness (`VAL-PAV-002`)
- Structure identifier & nearby-chainage reconciliation (`VAL-STR-002`)
- Culvert & drainage inventory reconciliation across >= 2 documents (`VAL-DRN-001`)
- BOQ duplicate item unit/rate consistency (`VAL-BOQ-003`)
- BOQ item sum vs cost estimate grand total (`VAL-COST-002`)

## 4. Unsupported / Deferred Relationships
- Cross-document traffic growth vs pavement MSA adequacy (requires verified IRC tables and axle-load extraction).
- Cross-document hydrological HFL vs bridge soffit clearance (requires HFL/soffit extraction and verified IRC bridge clearances).
