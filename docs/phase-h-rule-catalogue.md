# Phase H — Engineering Validation Rule Catalogue

**Total Active Rules:** 16 (9 existing Phases C–D + 7 new Phase H)  
**Catalogue Endpoint:** `GET /api/v1/validation/rules`

---

## 1. New Phase H Rules

| Rule ID | Name | Domain | Category | Version | Tolerance |
|---|---|---|---|---|---|
| `VAL-CH-003` | Chainage Span vs Project Length Consistency | `road_geometry` | `chainage` | `1.0.0` | `10 m` |
| `VAL-GEO-002` | Cross-Section Width Composition Consistency | `road_geometry` | `geometry` | `1.0.0` | `0.05 m` |
| `VAL-PAV-002` | Pavement Total Thickness Arithmetic Consistency | `pavement_engineering` | `pavement` | `1.0.0` | `1 mm` |
| `VAL-STR-002` | Structure Schedule Cross-Reference & Ambiguity Reconciliation | `structures_geotechnical` | `structure` | `1.0.0` | Exact identifier & subtype match |
| `VAL-DRN-001` | Drainage & Culvert Inventory Consistency | `drainage_hydraulics` | `drainage` | `1.0.0` | Exact identified culvert/drain count |
| `VAL-BOQ-003` | BOQ Duplicate Item & Unit-Rate Consistency | `cost_boq_compliance` | `boq` | `1.0.0` | Exact unit & rate match per `item_number` |
| `VAL-COST-002` | BOQ Sum vs Cost Estimate Total Consistency | `cost_boq_compliance` | `cost` | `1.0.0` | `0.01 INR_lakh` |

### Rule Specifications
- **`VAL-CH-003`:** Compares `max(end_m) - min(start_m)` across `chainage_range` entities against normalized `project_length` / `road_length` in metres. Returns `NOT_EVALUATED` if either is absent, `REVIEW_REQUIRED` if non-positive span or unconvertible unit, `PASS`/`FAIL` otherwise (subject to confidence policy).
- **`VAL-GEO-002`:** Verifies `carriageway_width == number_of_lanes * lane_width` when all three `road_geometry` inputs are present and normalized. Returns `NOT_EVALUATED` if any input is missing, `REVIEW_REQUIRED` on unnormalized units or pre-existing conflicts.
- **`VAL-PAV-002`:** Sums distinct pavement layer thicknesses in mm and compares against `TOTAL` / `TOTAL_THICKNESS` / `TOTAL_CRUST` / `CRUST_THICKNESS`. Returns `NOT_EVALUATED` if total thickness or `< 2` layers are extracted.
- **`VAL-STR-002`:** Uses `match_structures_conservatively()` (`CONFIDENT_MATCH`, `POSSIBLE_MATCH`, `AMBIGUOUS_MATCH`, `NO_MATCH`) to reconcile structures across sections/documents without silently merging unlabelled entries (`REVIEW_REQUIRED` on `POSSIBLE_MATCH`/`AMBIGUOUS_MATCH`).
- **`VAL-DRN-001`:** Reconciles identified culvert/drainage structures across at least 2 documents without inventing hydrological discharge or return-period criteria.
- **`VAL-BOQ-003`:** Groups BOQ items by `item_number` across schedules/documents and flags conflicting units or unit rates (`FAIL`), missing rates (`REVIEW_REQUIRED`), or consistent duplicates (`PASS`).
- **`VAL-COST-002`:** Sums normalized BOQ item amounts (`inr_lakh`) and compares against `cost_estimate` `grand_total` without inventing percentage deviation tolerances.

---

## 2. Preserved Existing Rules (Phases C–D)
`VAL-CH-001`, `VAL-CH-002`, `VAL-GEO-001`, `VAL-PAV-001`, `VAL-STR-001`, `VAL-BOQ-001`, `VAL-BOQ-002`, `VAL-COST-001`, `VAL-REQ-001`.

---

## 3. Deferred Rules (Authoritative Standards / Extraction Inputs Unavailable)
- IRC geometric design limits (horizontal curve radius, superelevation, stopping sight distance, ruling gradient).
- IRC:37 / IRC:58 pavement crust adequacy vs MSA and subgrade CBR.
- Hydrological catchment discharge and return-period hydraulic adequacy.
- Regional Schedule of Rates (SOR) unit-rate benchmarking.
