# Known Limitations
1. Render PostgreSQL requires `alembic upgrade head` (`0010_phase_n_full_authentication`) with `env.py` (`50124c3`) before `POST /api/v1/auth/guest` succeeds in production.
2. Render Free local filesystem storage is ephemeral; live Supabase S3 credentials previously returned `SignatureDoesNotMatch — HTTP 403`.
3. Tesseract OCR is absent locally and in `backend/Dockerfile`.
4. Real NHAI DPR PDFs are not stored in the repository; live Chrome automation could not run (`DevToolsActivePort` ENOENT).
