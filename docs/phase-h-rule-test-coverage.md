# Phase H — Rule Test-Coverage Matrix

**Total Active Rules:** 16 (`9` Phases C–D + `7` Phase H)

| Rule ID | Rule Name | Direct Test File(s) | Tested Scenarios |
|---|---|---|---|
| `VAL-CH-001` | Chainage Range Consistency | `test_stage4_validation.py`, `test_p1_extraction_normalization.py` | Valid, mismatch, decimal/km+m notations, missing |
| `VAL-CH-002` | Structure Chainage Consistency | `test_stage4_validation.py`, `test_phase_d_confidence.py` | Out-of-bounds, matched structures, unlabelled review |
| `VAL-CH-003` | Chainage Span vs Project Length | `test_phase_h_rules.py` | Missing (`NOT_EVALUATED`), km-to-m `PASS`, mismatch `FAIL`, `0.65` vs `0.64` confidence boundary |
| `VAL-GEO-001` | Road Geometry Parameter Consistency | `test_stage4_validation.py`, `test_projects.py` | Unit normalization, cross-doc mismatch |
| `VAL-GEO-002` | Cross-Section Width Composition | `test_phase_h_rules.py` | Missing (`NOT_EVALUATED`), `PASS`, `FAIL`, mixed `cm`/`m` `PASS`, zero lane count (`REVIEW_REQUIRED`) |
| `VAL-PAV-001` | Pavement Layer Thickness Consistency | `test_stage4_validation.py` | Layer mismatch, mm/m normalization |
| `VAL-PAV-002` | Pavement Total Thickness Arithmetic | `test_phase_h_rules.py` | Missing total (`NOT_EVALUATED`), exact sum `PASS`, mismatch `FAIL`, negative layer (`REVIEW_REQUIRED`) |
| `VAL-STR-001` | Structure Dimension Consistency | `test_stage4_validation.py` | Span/width conflicts, unlabelled review |
| `VAL-STR-002` | Structure Schedule & Ambiguity Reconciliation | `test_phase_h_rules.py`, `test_phase_h_cross_document_and_api.py` | `CONFIDENT_MATCH` (`PASS`), `POSSIBLE_MATCH` (`REVIEW_REQUIRED`), project-level persistence |
| `VAL-DRN-001` | Drainage & Culvert Inventory Consistency | `test_phase_h_rules.py` | Matching inventory (`PASS`), extra/missing culvert across docs (`FAIL`) |
| `VAL-BOQ-001` | BOQ Completeness & Unit Consistency | `test_stage4_validation.py` | Missing fields, duplicate unit conflicts |
| `VAL-BOQ-002` | BOQ Quantity x Rate Arithmetic | `test_stage4_validation.py` | Exact match, rounding, arithmetic `FAIL` |
| `VAL-BOQ-003` | BOQ Duplicate Item & Unit-Rate Consistency | `test_phase_h_rules.py` | Single item (`NOT_EVALUATED`), conflicting rate (`FAIL`), differing descriptions (`REVIEW_REQUIRED`) |
| `VAL-COST-001` | Cost Estimate Consistency | `test_stage4_validation.py`, `test_p1_extraction_normalization.py` | Lakh/crore normalization, component sum |
| `VAL-COST-002` | BOQ Sum vs Cost Estimate Total | `test_phase_h_rules.py` | Exact INR->lakh `PASS`, mismatch `FAIL`, negative amount (`REVIEW_REQUIRED`) |
| `VAL-REQ-001` | Explicit Engineering Requirement | `test_compliance_engine.py`, `test_stage4_validation.py` | Verified vs unverified standard gate |
