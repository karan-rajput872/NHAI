# Phase K — Baseline Audit

## 1. Repository & Environment Baseline
- **Project:** DPR SENTRY — NHAI Highway DPR Appraisal Platform (`DPR-Intelligence`)
- **Alembic Head:** `0009_phase_j_engineering_intelligence (head)`
- **Backend Test Baseline (prior run):** `141 passed, 2 skipped, 0 failed, 1 warning`
  - Skipped: `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` (Tesseract unavailable) and `test_phase_e_postgres_integration.py` (`TEST_POSTGRES_URL` unavailable).
- **Frontend Build Baseline:** `tsc -b && vite build` passed (`0` errors).
- **Docker CLI:** Not available on local Windows host (`Get-Command docker` returned empty).

## 2. Deployed Endpoints & Observed Failure Root Cause (K10)
- **Frontend URL:** `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`
- **Backend URL:** `https://dpr-intelligence-api.onrender.com` (OpenAPI & `/api/v1/health` verified healthy; `/api/v1/projects` returns `401` unauthenticated).
- **Root Causes of `API Offline` / `Backend API is unreachable` / `Unexpected token '<', '<!doctype ...' is not valid JSON`:**
  1. In `frontend/src/services/api.ts`, when `VITE_API_BASE_URL` is absent at Vite build time in production (`import.meta.env.PROD`), `API_BASE_URL` fell back to `'/api/v1'`. On Vercel, `frontend/vercel.json` rewrites `/(.*)` to `/index.html`, causing `/api/v1/health` to return HTTP `200` with `text/html` (`<!doctype html>...`), which `response.json()` attempted to parse as JSON.
  2. `requestJson` and `extractionService.ts` called `response.json()` unconditionally without validating `content-type` or detecting HTML fallback/proxy error pages.
  3. `DprSessionContext.tsx` collapsed all health failures (`503` not ready, `401` unauthorized, HTML invalid response, network unreachable) into a single `backendOnline = false` (`API Offline`) state.
  4. `extractionService.ts` and `documentService.ts` XHR/fetch helpers did not consistently attach `buildAuthHeaders()`.

## 3. Additional Gaps Identified (K1–K12)
- **K4 / K7:** `readiness_probe` (`GET /api/v1/health/ready`) and `admin_diagnostics` (`GET /api/v1/admin/diagnostics`) did not flag ephemeral/relative upload storage (`uses_relative_upload_dir`) or SQLite in production as a non-production-ready storage warning.
- **K5:** `storage_journal.py` needed explicit tests for malformed/corrupted JSON journal entries and concurrent/repeated recovery safety.
- **K8:** `main.py` lacked a global unhandled-exception handler guaranteeing secret-free JSON `500` responses with `request_id` in production (without leaking tracebacks).
- **K11:** `backend/.dockerignore` was missing, and `backend/Dockerfile` lacked a `HEALTHCHECK` instruction.
- **K12:** Frontend API response parsing, HTML-response rejection, unauthorized (`401`) vs offline distinction, and health-status classification lacked automated unit tests.
