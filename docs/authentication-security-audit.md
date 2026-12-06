# Authentication Security Audit

- **Password Hashing:** Server-side bcrypt/passlib hashing via `hash_password`/`verify_password`; plaintext passwords are never stored or logged.
- **Refresh Tokens:** Opaque random tokens (`generate_opaque_token`), SHA-256 hashed (`hash_opaque_token`) in `refresh_sessions`, rotated on `/api/v1/auth/refresh`, with token-family reuse revocation.
- **Action Tokens:** Single-use SHA-256 hashed tokens in `auth_action_tokens` for password reset and email verification.
- **CORS & Isolation:** Wildcard `*` and path-containing origins rejected; cross-user and guest-to-user project/document access denied; admin routes require `ADMIN` role.
