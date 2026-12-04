# DPR Intelligence — Standards Registry (`standards_sources`)

## 1. Purpose
`StandardSourceRecord` (`backend/app/models/standard_source.py`) stores versioned engineering standards and project-specific technical requirements without overwriting historical editions.

## 2. Lifecycle & Verification States
- `SOURCE_UNVERIFIED`: Default on creation (`POST /api/v1/standards`). Also automatically restored if a `VERIFIED` source's substantive metadata is edited via `PATCH`.
- `PARTIAL`: Administratively reviewed with incomplete clause/edition scope; **cannot** authorize compliance `PASS`/`FAIL`.
- `VERIFIED`: Administratively verified with required provenance (`edition`/`publication_year`, `clause_reference`/`page_reference`, `source_uri`/`source_sha256`, `verifier_id`, `verification_notes`).
- `DEPRECATED`: Superseded source preserved for historical `evaluation_trace.source_snapshot` reproducibility.

## 3. Endpoints (`/api/v1/standards`)
- `POST /api/v1/standards`: Register source (`SOURCE_UNVERIFIED`, `409` on duplicate `source_code`).
- `GET /api/v1/standards`: List & filter (`authority`, `document_code`, `edition`, `verification_status`, `publication_year`).
- `GET /api/v1/standards/readiness`: 6-domain engineering readiness matrix (optional `document_id`).
- `GET /api/v1/standards/{source_id}`: Retrieve source record.
- `PATCH /api/v1/standards/{source_id}`: Update metadata (resets `VERIFIED` -> `SOURCE_UNVERIFIED` on substantive changes).
- `POST /api/v1/standards/{source_id}/verify`: Admin-gated verification (`403` by default unless `STANDARDS_ADMIN_VERIFICATION_ENABLED=true` and valid `X-Standards-Admin-Token` is provided).
- `POST /api/v1/standards/{source_id}/deprecate`: Admin-gated deprecation.
