# Authentication Security Review

- **Password Hashing:** Argon2id (`pwdlib`) with 8–128 char policy; never truncated or logged.
- **Refresh Token Security:** Cryptographically random 48-byte tokens stored as SHA-256 hashes (`refresh_sessions.token_hash`), rotated on every `/auth/refresh`, with automatic `token_family_id` revocation on reuse detection.
- **Google OIDC Security:** RS256 JWKS verification (`https://www.googleapis.com/oauth2/v3/certs`), `iss`, `aud`, `exp`, and `email_verified === true`; stable `provider_subject` (`sub`) stored in `external_identities`; unlinking blocked if `has_password === false`.
- **Recovery & Verification:** Single-use SHA-256 hashed tokens in `auth_action_tokens`; `/auth/forgot-password` never reveals account existence; password reset revokes all active refresh sessions.
- **Rate Limiting & Isolation:** IP-scoped rate limiting on `/register`, `/login`, `/google`, `/guest`, `/refresh`, `/forgot-password`, `/reset-password`, `/verify-email` (`RATE_LIMIT_AUTH_PER_MINUTE`). Cross-user and guest-vs-registered isolation enforced via `authorize_project_read`/`write` (`403`).
- **Limitation:** `SlidingWindowRateLimiter` remains process-local in-memory.
