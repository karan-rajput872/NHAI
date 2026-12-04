# DPR Intelligence — Source Verification & Administrative Gate

- Public registration (`POST /api/v1/standards`) always initializes records as `SOURCE_UNVERIFIED`.
- Verification (`POST /api/v1/standards/{source_id}/verify`) and deprecation (`.../deprecate`) are protected by `_require_admin_verification_gate()` (`backend/app/api/routes/standards.py`):
  - Disabled by default (`STANDARDS_ADMIN_VERIFICATION_ENABLED=false`).
  - Requires explicit `STANDARDS_ADMIN_TOKEN` matched via `hmac.compare_digest` on `X-Standards-Admin-Token` until Phase F RBAC is implemented.
- Only `VERIFIED` sources with edition/year, clause/page, and URI/SHA-256 provenance can authorize `STANDARDS_COMPLIANCE` `PASS`/`FAIL` verdicts.
