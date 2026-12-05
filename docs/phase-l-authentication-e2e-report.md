# Phase L — Authentication E2E Report
- **Verified in `backend/tests/test_phase_l_e2e.py` & `test_authentication.py`:**
  - Unauthenticated `GET /api/v1/projects` -> `401`.
  - Invalid login credentials -> `401`.
  - Valid `POST /api/v1/auth/login` -> `200` + HS256 JWT.
  - `GET /api/v1/auth/me` with `Authorization: Bearer <token>` -> `200` with user identity.
  - Login rate limiting (`429`) verified in `test_phase_k_storage_security_observability.py`.
- **Frontend:** `DprSessionContext.tsx` restores `/auth/me` on mount when token is in `sessionStorage` and clears token on `401` or `Sign out`.
