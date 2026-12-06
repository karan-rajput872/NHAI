# Registration `Not Found` (404) Root-Cause Report

**Date:** 2026-12-06  
**Repository:** `https://github.com/karan-rajput872/NHAI` (`main @ aba7284`)  
**Frontend URL:** `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app/register`  
**Backend API Base:** `https://dpr-intelligence-api.onrender.com/api/v1`

---

## 1. Exact Reproduction Against Live Render
- **Request URL:** `POST https://dpr-intelligence-api.onrender.com/api/v1/auth/register`
- **Request Origin:** `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`
- **Payload Fields (`RegisterRequest`):** `full_name`, `email`, `password`, `confirm_password`, `accept_terms`
- **Actual HTTP Status:** `404 Not Found`
- **Actual `Access-Control-Allow-Origin` Header:** `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`
- **Actual Response Body:** `{"detail":"Not Found"}`

---

## 2. Local vs Deployed OpenAPI Contract Comparison
| Method | Route | Local (`aba7284`) | Deployed Render | Status |
|---|---|---|---|---|
| `POST` | `/api/v1/auth/register` | `True` (97 paths) | **`False`** (78 paths) | **Deployment drift** |
| `POST` | `/api/v1/auth/login` | `True` | `True` | Present (returns `500` on live Render) |
| `POST` | `/api/v1/auth/google` | `True` | **`False`** | **Deployment drift** |
| `POST` | `/api/v1/auth/refresh` | `True` | **`False`** | **Deployment drift** |
| `POST` | `/api/v1/auth/logout` | `True` | **`False`** | **Deployment drift** |
| `GET` | `/api/v1/auth/me` | `True` | `True` | Present |
| `POST` | `/api/v1/auth/guest` | `True` | **`False`** | **Deployment drift** |
| `GET` | `/api/v1/health/live` | `True` | **`False`** | **Deployment drift** |
| `GET` | `/api/v1/health/ready` | `True` | **`False`** | **Deployment drift** |
| `GET` | `/api/v1/admin/diagnostics` | `True` | **`False`** | **Deployment drift** |

---

## 3. Root Cause
- **Primary Cause — Render Backend Deployment Drift:** Vercel auto-deployed the new frontend (`RegisterPage.tsx` -> `POST /api/v1/auth/register`), whereas the Render backend (`https://dpr-intelligence-api.onrender.com`) is still running an older **78-path** build that does not include `/api/v1/auth/register`, `/api/v1/auth/google`, `/api/v1/auth/refresh`, `/api/v1/auth/logout`, `/api/v1/auth/guest`, or migration `0010_phase_n_full_authentication`.
- **Frontend/Backend Contract Alignment:** Local `frontend/src/services/authService.ts` (`registerWithCredentials`) and `backend/app/api/routes/auth.py` (`@router.post("/register", response_model=TokenResponse)`) match cleanly on URL (`/api/v1/auth/register`), HTTP method (`POST`), and payload schema (`full_name`, `email`, `password`, `confirm_password`, `accept_terms`).
- **Secondary Blocker on Registration Page:** `VITE_GOOGLE_CLIENT_ID` is unset in Vercel, causing `GoogleSignInButton.tsx` to display `Google Sign-In requires VITE_GOOGLE_CLIENT_ID to be configured.`

---

## 4. Required Actions
- **Backend Code Changes:** None required for `/auth/register` locally; `aba7284` already contains the complete registration route and CORS/500 error-header hardening.
- **Render Redeployment & Migration Required:** Deploy `main @ aba7284` to Render and run `alembic upgrade head` (`0010_phase_n_full_authentication`) with user approval.
- **Vercel Env & Rebuild Required:** Set `VITE_GOOGLE_CLIENT_ID` on Vercel and redeploy frontend.
