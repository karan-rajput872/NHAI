# Security Audit
Ownership checks (`require_project_access`, `require_document_access`), guest isolation (`403` cross-guest, `403` on `/admin/*`), Argon2id hashing, SHA-256 hashed refresh/action tokens, path-traversal guards, and secret-free health/config outputs are verified. No secrets are exposed in frontend or logs.
