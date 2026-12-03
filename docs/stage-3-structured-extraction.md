# Stage 3: Structured Highway Engineering Information Extraction

**Project:** DPR Intelligence — NHAI Innovation Hackathon 8.0  
**Scope:** Deterministic extraction, normalization, provenance tracking, and persistence over Stage 2 pages and tables. *(Compliance/IRC/MoRTH validation belongs to Stage 4 and is not implemented here.)*

---

## 1. Architecture
- **Persistence (`backend/app/models/extracted_entity.py`):** `ExtractedEntityRecord` (`extracted_entities` table) linked via `ON DELETE CASCADE` to `documents.id` and `ON DELETE SET NULL` to `document_tables.id`.
- **Normalizers (`backend/app/extraction/normalizers.py`):** Chainage, dimension/unit, and Indian currency/amount normalizers.
- **Extractors (`backend/app/extraction/text_extractor.py`, `table_extractor.py`):** Deterministic regex/label extractors over `DocumentPageRecord` and header-driven extractors over `DocumentTableRecord`.
- **Service (`backend/app/services/extraction_service.py`):** Transaction-safe, idempotent extraction orchestrator (`run_document_extraction`) plus paginated query/summary helpers.
- **API (`backend/app/api/routes/extraction.py`):** Mounted under `/api/v1/documents`.

## 2. Entity Schema (`extracted_entities`)
Queryable columns: `id`, `document_id`, `entity_type`, `entity_subtype`, `field_name`, `raw_value`, `normalized_value`, `normalized_unit`, `attributes` (JSON), `page_number`, `source_table_id`, `source_row_index`, `source_text`, `extraction_method`, `confidence`, `extraction_status`, `created_at`, `updated_at`.

## 3. Extraction Methodology
1. Read persisted `document_pages` and `document_tables` (no PDF re-parsing, no external AI calls).
2. Extract labeled fields and patterns from page text, then conservative header-matched rows from tables.
3. Deduplicate identical `(entity_type, field_name, raw_value, page_number, source_table_id, source_row_index)` candidates.
4. Atomically replace previous entities for `document_id` inside one SQLite transaction (rollback preserves prior results on failure).

## 4. Supported Categories & Fields
- `project_metadata`: `project_name`, `nh_number`, `state`, `district`, `package_number`, `project_length`, `road_category`, `design_speed`, `project_authority`, `concessionaire`.
- `chainage`: `chainage_range`, `chainage` (strict `km+mmm` format).
- `road_geometry`: `road_length`, `carriageway_width`, `lane_width`, `shoulder_width`, `median_width`, `formation_width`, `right_of_way`, `number_of_lanes`.
- `pavement_design`: `GSB`, `WMM`, `WBM`, `DBM`, `BC`, `PQC`, `DLC`, `CTSBM`, `SMA`, `SDBC` thickness and optional chainage.
- `structure`: `Major Bridge`, `Minor Bridge`, `ROB`, `RUB`, `VUP`, `PUP`, `Culvert`, `Flyover`, `Underpass` with chainage, span, openings, dimensions.
- `boq_schedule`: `item_number`, `description`, `quantity`, `unit`, `rate`, `amount`, `chainage` from BOQ tables.
- `cost_estimate`: `construction_cost`, `land_acquisition_cost`, `utility_shifting_cost`, `grand_total_cost`, and cost-table rows.
- `traffic_survey`: `aadt`, `traffic_volume_pcu`, `cbr`, `msa`.

## 5. Normalization Rules
- **Chainage:** `0+000` → `0` `metres`, `12+500` → `12500` `metres`; invalid formats (`12+50`) and math (`10+20+30`) are rejected.
- **Units:** `50 mm` → `50` `millimetres`; `1.5 m` in `pavement` domain → `1500` `millimetres`; `1.5 m` in `geometry` domain → `1.5` `metres`; missing/unknown units → `extraction_status="ambiguous"`.
- **Amounts:** Preserves `raw_value`; normalizes Indian comma notation (`Rs. 1,25,00,000.50` → `12500000.5` `INR`, `INR 412.75 Crore` → `412.75` `INR_crore`).

## 6. Confidence Methodology
Evidence-based float (`0.45`–`0.92`, never `1.0`):
- Labeled text / structured table header match: `0.85`–`0.92`.
- Partial structure without dimensions: `0.68`.
- Ambiguous unlabeled number (e.g. `DBM - 65` without unit): `0.45`.

## 7. Provenance Strategy
Every entity stores `document_id`, `page_number`, `source_table_id` (if table-derived), `source_row_index` (if table-derived), `source_text` snippet, `extraction_method`, and `confidence`.

## 8. API Documentation (For Frontend Integration)

- `POST /api/v1/documents/{document_id}/extract` — Runs idempotent extraction (`200 OK`).
  ```json
  {
    "document_id": "uuid",
    "original_filename": "nh44_dpr.pdf",
    "overall_status": "partial",
    "total_entities_extracted": 23,
    "counts_by_type": {"chainage": 3, "pavement_design": 5, "boq_schedule": 2},
    "counts_by_status": {"extracted": 22, "ambiguous": 1},
    "pages_inspected": 2,
    "tables_inspected": 1,
    "pages_needing_ocr": 0,
    "warnings": [],
    "extracted_at": "2026-12-03T10:00:00Z"
  }
  ```
- `GET /api/v1/documents/{document_id}/extraction?page=1&page_size=25&entity_type=boq_schedule` — Paginated entity list.
- `GET /api/v1/documents/{document_id}/extraction/summary` — Counts by type/status and `overall_status`.
- `GET /api/v1/documents/{document_id}/extraction/{entity_id}` — Single entity detail.

## 9. Limitations
- Deterministic regex/table-header heuristics only; scanned pages (`needs_ocr=True`) are flagged (`needs_ocr`) rather than OCR-processed.
- Multi-line wrapped prose or non-standard unlabelled tables may yield `partial` or `not_found`.
- **No compliance judgment** (IRC/MoRTH pass/fail) is performed in Stage 3.

## 10. Test Coverage
Covered in [test_stage3_extraction.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/tests/test_stage3_extraction.py): normalizers, chainage/pavement/structure/BOQ/cost extraction, ragged tables, provenance, cross-session persistence, idempotency, rollback safety, cascade delete, `needs_ocr`, `not_found`, filtering, and pagination.

## 11. Example Extracted Entities
- **Chainage Range:** `raw_value="0+000 to 12+500"`, `normalized_value="0-12500"`, `normalized_unit="metres"`, `confidence=0.92`.
- **Pavement Layer:** `raw_value="DBM 50 mm"`, `normalized_value="50"`, `normalized_unit="millimetres"`, `confidence=0.9`.
- **BOQ Item:** `raw_value="Earthwork Excavation"`, `normalized_value="12500"`, `normalized_unit="cum"`, `source_table_id="<uuid>"`, `source_row_index=1`, `confidence=0.9`.
