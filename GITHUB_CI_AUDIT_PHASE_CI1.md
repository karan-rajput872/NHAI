# DPR SENTRY — PHASE CI.1: GITHUB CHECKS & CI FAILURE AUDIT

**Project:** DPR SENTRY (NHAI Innovation Hackathon 8.0)  
**Repository:** `https://github.com/karan-rajput872/NHAI.git`  
**Date:** 2026-12-04  
**Scope:** Audit-only investigation of `.github/workflows/`, GitHub commit statuses and check runs across the seven flagged commits (`a6a5689`, `e6f37a3`, `d5f9564`, `e29029f`, `b8d9e16`, `842d2fe`, `cbc7de0`), root-cause grouping, local vs. remote comparison, and CI architecture recommendations. No source files, workflow files, branch protections, or GitHub states were modified.

---

## 1. Existing workflow inventory

Inspected both the local workspace (`HEAD` at `a6a5689` on branch `frontend`) and the remote GitHub repository (`karan-rajput872/NHAI`):

- **`.github/workflows/` directory:** **Missing** (`Test-Path .github` returned `False`; no `.github/` directory exists anywhere in the repository).
- **YAML workflow files:** **0** (`0` backend workflows, `0` frontend workflows, `0` integration/security workflows).
- **GitHub Actions tab (`https://github.com/karan-rajput872/NHAI/actions`):** Displays GitHub's empty onboarding page (*"Automate your workflow from idea to production"*), confirming **zero GitHub Actions workflows or workflow runs exist remotely**.
- **Branch protection (`GET /repos/karan-rajput872/NHAI/branches/main/protection`):** Returned `401 Unauthorized` (`"Requires authentication"`), so branch protection settings/required status checks cannot be read without an authenticated repo-admin token.
- **Active external GitHub App / Commit Status integrations observed on GitHub:**
  1. **`Vercel – highwayauthority`** (`https://vercel.com/priyanshukaran25-5139/highwayauthority/...`) — Legacy Commit Status context; succeeding on every checked commit (`777edc3` through `a6a5689`).
  2. **`Vercel – nhai`** (`https://vercel.com/priyanshukaran25-5139/nhai/...`) — Legacy Commit Status context; failing on all 7 commits starting at `cbc7de0`.
  3. **`Vercel Preview Comments`** (GitHub Check Run on PR #1 head `842d2fe`, app slug `vercel`) — Succeeded.
- **Frontend deployment config present in repo:** `frontend/vercel.json` (SPA rewrite `/(.*) -> /index.html`). No root `vercel.json`, `Dockerfile`, `render.yaml`, or `Procfile` exists.

---

## 2. All seven commit status investigations

Retrieved via unauthenticated GitHub REST API (`/repos/karan-rajput872/NHAI/commits/{sha}/status` and `/check-runs`) and GitHub's `/commit/{sha}/status-details` + `/commit/{sha}/checks` endpoints (note: `b8d9e16` and `cbc7de0` encountered the unauthenticated `api.github.com` 60 req/hr IP rate limit on `/status`, so their exact status strings and deployment IDs were verified via GitHub's `/commit/{sha}/status-details` endpoint).

| Commit | Summary & Scope | Rollup | Passing Checks / Statuses | Failing Status | Failing Deployment ID / Target URL |
|---|---|---|---|---|---|
| `a6a5689` | `fix(phase-e): restore SQLite FK PRAGMA on migration failure and add closure report` (`backend/` + `backend/docs/` only) | `1 / 2 checks OK` (`failure`) | `Vercel – highwayauthority` (`success`, `Deployment has completed`, `updated_at=2026-12-04T07:44:25Z`) | `Vercel – nhai` (`failure`, `updated_at=2026-12-04T07:44:29Z`) | `dpl_5YABF8PZkLrR2z6a8iKJDnMfuWds` (`https://vercel.com/priyanshukaran25-5139/nhai/5YABF8PZkLrR2z6a8iKJDnMfuWds`) |
| `e6f37a3` | `feat(phase-e): PostgreSQL compatibility, Alembic migrations & DB safety audit` (`backend/` + `docs/` only) | `1 / 2 checks OK` (`failure`) | `Vercel – highwayauthority` (`success`, `Deployment has completed`, `updated_at=2026-12-04T07:29:43Z`) | `Vercel – nhai` (`failure`, `updated_at=2026-12-04T07:29:31Z`) | `dpl_HwYTqi4dcTVqLVJqTLb7N3HwBRbg` (`https://vercel.com/priyanshukaran25-5139/nhai/HwYTqi4dcTVqLVJqTLb7N3HwBRbg`) |
| `d5f9564` | `feat(backend): complete P0-P1, Phase B-D extraction, compliance & confidence-aware validation` (`backend/` + `docs/` only) | `1 / 2 checks OK` (`failure`) | `Vercel – highwayauthority` (`success`, `Deployment has completed`, `updated_at=2026-12-04T06:51:46Z`) | `Vercel – nhai` (`failure`, `updated_at=2026-12-04T06:51:31Z`) | `dpl_BwRiEgE5QwFzvsaK87uXvAi7eeup` (`https://vercel.com/priyanshukaran25-5139/nhai/BwRiEgE5QwFzvsaK87uXvAi7eeup`) |
| `e29029f` | `Add backend OCR pipeline, OCR tests, and backend audit/OCR docs` (`backend/` + `docs/` only) | `1 / 2 checks OK` (`failure`) | `Vercel – highwayauthority` (`success`, `Deployment has completed`, `updated_at=2026-12-03T18:26:41Z`) | `Vercel – nhai` (`failure`, `updated_at=2026-12-03T18:26:44Z`) | `dpl_FNPuKCJ2w67iXbG3FYfMZz13b4g4` (`https://vercel.com/priyanshukaran25-5139/nhai/FNPuKCJ2w67iXbG3FYfMZz13b4g4`) |
| `b8d9e16` | `Merge pull request #1 from karan-rajput872/frontend` (merges `842d2fe` into `main`) | `1 / 2 checks OK` (`failure`) | `Vercel – highwayauthority` (`success`, `Deployment has completed`) | `Vercel – nhai` (`failure`) | `dpl_8K8qUMffTXTCvHM7hdRyu3AsdvDb` (`https://vercel.com/priyanshukaran25-5139/nhai/8K8qUMffTXTCvHM7hdRyu3AsdvDb`) |
| `842d2fe` | `Merge latest backend Stages 2-6 from origin/main into frontend` (PR #1 head) | `2 / 3 checks OK` (`failure`) | `Vercel – highwayauthority` (`success`), `Vercel Preview Comments` (`check_run_id=144404781122`, `conclusion='success'`, `✅ No unresolved feedback`) | `Vercel – nhai` (`failure`, `updated_at=2026-12-03T15:41:47Z`) | `dpl_8tavme2az4zksRM4tawWfvDt2P7x` (`https://vercel.com/priyanshukaran25-5139/nhai/8tavme2az4zksRM4tawWfvDt2P7x`) |
| `cbc7de0` | `Implement Stages 2-6: persistence, P0 hardening, extraction, validation, observations, and reporting` (`backend/` + `frontend/` + `docs/`) | `1 / 2 checks OK` (`failure`) | `Vercel – highwayauthority` (`success`, `Deployment has completed`) | `Vercel – nhai` (`failure`) | `dpl_A5YFh8EhPwCfAgHc4JdSFEBesGQ7` (`https://vercel.com/priyanshukaran25-5139/nhai/A5YFh8EhPwCfAgHc4JdSFEBesGQ7`) |

*(Baseline comparison: `777edc3` `"Initial DPR Intelligence project foundation"` had `1 / 1 checks OK` (`state='success'`) with only `Vercel – highwayauthority` (`updated_at=2026-12-03T15:03:33Z`), prior to `Vercel – nhai` being attached.)*

---

## 3. Exact failed job and step

- **Workflow name:** None (not a GitHub Actions workflow). All 7 failures are external **Vercel GitHub App Commit Status** checks (`context='Vercel – nhai'`).
- **Check/job name:** `Vercel – nhai` (project `priyanshukaran25-5139/nhai`).
- **Check conclusion:** `failure`.
- **Exact GitHub status description (identical pattern across all 7 commits):**
  ```text
  Deployment has failed — run this Vercel CLI command: npx vercel inspect dpl_<DEPLOYMENT_ID> --logs
  ```
- **Affected surface:** Reported on GitHub against **both** frontend/mixed commits (`cbc7de0`, `842d2fe`, `b8d9e16`) and pure backend-only commits (`e29029f`, `d5f9564`, `e6f37a3`, `a6a5689`).
- **Log access limitation (explicitly reported):**
  - `https://api.vercel.com/v13/deployments/dpl_5YABF8PZkLrR2z6a8iKJDnMfuWds` returned **`HTTP 403: Forbidden`** (Vercel deployment logs are private to the `priyanshukaran25-5139` Vercel account/team).
  - Neither `gh` CLI nor an authenticated `vercel` CLI session is present locally.
  - Because Vercel build logs are authentication-gated, the exact internal Vercel build step/log excerpt inside `dpl_*` cannot be directly retrieved from unauthenticated requests.
- **Exact steps to retrieve the Vercel build logs:**
  1. Authenticate with the Vercel account/team owning `priyanshukaran25-5139/nhai`:
     ```powershell
     npx vercel login
     ```
  2. Inspect the latest failing deployment (`a6a5689`) and earlier deployments:
     ```powershell
     npx vercel inspect dpl_5YABF8PZkLrR2z6a8iKJDnMfuWds --logs
     npx vercel inspect dpl_8tavme2az4zksRM4tawWfvDt2P7x --logs
     npx vercel inspect dpl_A5YFh8EhPwCfAgHc4JdSFEBesGQ7 --logs
     ```
  3. Or open `https://vercel.com/priyanshukaran25-5139/nhai/5YABF8PZkLrR2z6a8iKJDnMfuWds` while signed in to the Vercel dashboard (`priyanshukaran25-5139`).

---

## 4. Root-cause analysis

### Observed Facts
1. **Zero CI test execution exists:** Neither `.github/workflows/` nor any GitHub Actions runs exist. No Python `pytest`, `compileall`, Alembic, `tsc`, or `vite build` checks are running in GitHub CI.
2. **Duplicate Vercel project attachment:** Two separate Vercel projects (`highwayauthority` and `nhai`) are connected to `karan-rajput872/NHAI`.
   - `Vercel – highwayauthority` succeeded on **all 8** `main` commits (`777edc3` through `a6a5689`), including PR #1 (`842d2fe` + `Vercel Preview Comments`).
   - `Vercel – nhai` appeared starting at `cbc7de0` and failed on **all 7** commits (`cbc7de0` through `a6a5689`).
3. **Failure is independent of `frontend/` code changes:** Commits `e29029f`, `d5f9564`, `e6f37a3`, and `a6a5689` modified **zero** files under `frontend/`, yet `Vercel – nhai` failed within seconds (`updated_at` ~3–4 seconds apart from `highwayauthority`) on every single one of them, while `Vercel – highwayauthority` succeeded on the exact same commits.
4. **Local frontend build is green:** Both `tsc -p tsconfig.app.json --noEmit` and `vite build` succeed locally with exit code `0`.

### Inferred Root Cause (to confirm via `vercel inspect --logs`)
- **Primary CI/Check Failure Cause (External Deployment Config):** `Vercel – nhai` is almost certainly a redundant or misconfigured Vercel project linked to `karan-rajput872/NHAI` without `Root Directory` set to `frontend` (so Vercel attempts to build at the monorepo root where no `package.json` or `vercel.json` exists, or fails on a project-level build/env setting), AND without an Ignored Build Step for backend-only commits. Meanwhile, `Vercel – highwayauthority` is configured to build `frontend/` and passes consistently.
- **Structural CI Gap (Missing Automated Checks):** Even if `Vercel – nhai` were fixed or unlinked, GitHub currently has **no automated backend or frontend test/build CI**, which previously allowed host-level backend boot regressions (fixed locally in Phase B2.1) and missing-CI blind spots to go undetected on pushes/PRs.

---

## 5. Recurring failure patterns

Evaluated every potential recurring CI failure category across the 7 commits:

| Category | Status on GitHub | Local Observation | Recurring Across Commits? |
|---|---|---|---|
| **External Vercel `nhai` project failure** | Failing on all 7 commits (`cbc7de0`..`a6a5689`) | N/A (external Vercel config; `highwayauthority` passes) | **Yes — 7/7 commits** |
| **Missing `.github/workflows/` CI** | No Actions workflows or runs exist | Verified `Test-Path .github` = `False` | **Yes — entire repo history** |
| **Python version mismatch** | Not executed in CI | Local `backend/.venv` uses Python `3.12.10`; `README.md` previously referenced `3.11` (updated in B2.1) | Not a CI failure yet (no CI) |
| **Dependency installation / optional packages** | Not executed in CI | `requirements.txt` installs cleanly (`pip check` = 0 errors); prior boot crash on missing optional deps fixed locally in B2.1 (`report_service.py`) | Latent CI risk without lock/CI |
| **Missing Tesseract system binary** | Not executed in CI | `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` skips locally (`tesseract.exe` absent) | Latent CI skip unless `tesseract-ocr` installed in CI |
| **PostgreSQL service availability** | Not executed in CI | `test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d` skips locally (`TEST_POSTGRES_URL` unset) | Latent CI skip unless Postgres service container added |
| **Environment variables & secrets** | Not executed in CI (`nhai` Vercel env unverified) | Backend uses safe dev defaults (`Settings`); `TEST_POSTGRES_URL` optional | Potential factor in `nhai` Vercel config |
| **Incorrect working directories** | Likely cause of `Vercel – nhai` failure (root vs. `frontend/`) | Backend commands require `cd backend`; frontend commands require `cd frontend` | **Yes — suspected 7/7 on `Vercel – nhai`** |
| **Frontend `npm` / `tsc` / `vite build`** | Passing on `Vercel – highwayauthority` (7/7 + `777edc3`) | `tsc` exit `0`, `vite build` exit `0` | No — frontend builds cleanly |
| **Test collection, execution & migrations** | Not executed in CI | `96 passed, 2 skipped` (`98` collected); Alembic migrations pass in SQLite tests | No local failures |
| **Windows/Linux compatibility** | Not executed in CI | Local Windows paths work; `pdf_renderer.py` already handles Linux DejaVu vs. Windows Arial fallback | Needs Linux runner verification in CI |
| **Workflow permissions** | No workflows exist | N/A | N/A |

---

## 6. Local versus remote test comparison

| Check | Local Outcome (Current Workspace) | Remote GitHub Outcome | Notes |
|---|---|---|---|
| **Backend compilation** (`.\.venv\Scripts\python.exe -B -m compileall -q app tests`) | **Passed** (`exit 0`) | Not run on GitHub | Zero CI workflow exists |
| **Backend dependency check** (`.\.venv\Scripts\python.exe -m pip check`) | **Passed** (`No broken requirements found.`) | Not run on GitHub | Local `.venv` matches `backend/requirements.txt` |
| **Backend unit & SQLite tests** (`pytest -p no:cacheprovider -v`) | **Passed** (`96 passed, 2 skipped` in `39.46s`) | Not run on GitHub | Includes B2.1 lazy-renderer boot fix & tests (local-only so far) |
| **Backend real Tesseract OCR test** | **Skipped** (`tesseract.exe` absent on Windows host) | Not run on GitHub | Would run on Linux CI with `apt-get install tesseract-ocr tesseract-ocr-eng` |
| **Backend live PostgreSQL integration test** | **Skipped** (`TEST_POSTGRES_URL` unset locally) | Not run on GitHub | Would run on GitHub Actions with `postgres:16` service container |
| **Frontend TypeScript check** (`.\node_modules\.bin\tsc.cmd -p tsconfig.app.json --noEmit`) | **Passed** (`exit 0`) | Covered implicitly by `Vercel – highwayauthority` (`success`) | `frontend/package.json` `"build"` runs `tsc -b && vite build` |
| **Frontend production build** (`vite build`) | **Passed** (`exit 0`, 1683 modules, `7.22s`) | `Vercel – highwayauthority`: **Passed** (`success`) on all commits; `Vercel – nhai`: **Failed** on all 7 commits | Confirms frontend source is healthy; `Vercel – nhai` failure is project-configuration-specific |
| **Frontend unit tests** | **None defined** (`frontend/package.json` has `dev`, `build`, `preview` only) | Not run on GitHub | No Vitest/Jest suite exists yet |

---

## 7. Historical versus current failure distinction

- **Current branch status (`git branch -a -vv`):**
  - Local `frontend` (`HEAD` = `a6a5689`) is fast-forwarded to `origin/main` (`a6a5689`) and is **5 commits ahead of `origin/frontend`** (`842d2fe`).
  - Local `main` remains at `777edc3` (`behind 8`).
  - Working tree contains uncommitted Phase B2.1 backend fixes/cleanups and local audit reports (`BACKEND_*.md`, `FRONTEND_*.md`, `INTEGRATION_GAP_REPORT.md`).
- **Merged vs. unmerged commits:**
  - `cbc7de0`, `842d2fe` (PR #1 head), `b8d9e16` (PR #1 merge), `e29029f`, `d5f9564`, `e6f37a3`, and `a6a5689` are **all already merged into `origin/main`**.
  - `a6a5689` is the **current HEAD of `origin/main`** and **still exhibits the `1 / 2 checks OK` failure** (`Vercel – nhai` failed at `2026-12-04T07:44:29Z`).
  - Therefore, the `Vercel – nhai` failure is **both historical (from `cbc7de0` onward) and active on current `origin/main` (`a6a5689`)**, whereas `Vercel – highwayauthority` is green across both historical commits and current `origin/main`.
  - None of the 7 commits have a GitHub Actions workflow run; the latest commit (`a6a5689`) only has the two Vercel commit statuses.

---

## 8. Recommended CI architecture

### A. Backend CI (`.github/workflows/backend-ci.yml`)
- **Triggers:** `push` and `pull_request` on `main` and `frontend` (with `paths` filter covering `backend/**`, `docs/**`, and `.github/workflows/backend-ci.yml`, plus `workflow_dispatch`).
- **Runner & Python:** `ubuntu-latest`, `actions/setup-python@v5` with Python `3.12` and `pip` cache (`cache-dependency-path: backend/requirements.txt`).
- **System dependencies:** `sudo apt-get update && sudo apt-get install -y tesseract-ocr tesseract-ocr-eng` so `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` executes instead of skipping.
- **PostgreSQL service container:** `postgres:16-alpine` on port `5432` with healthcheck (`pg_isready`), setting `TEST_POSTGRES_URL=postgresql+psycopg://postgres:postgres@localhost:5432/dpr_test` so `test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d` executes in CI.
- **Steps (with `working-directory: backend`):**
  1. `python -m pip install --upgrade pip && pip install -r requirements.txt`
  2. `pip check`
  3. `python -B -m compileall -q app tests`
  4. `alembic upgrade head` (against a clean SQLite path and/or the CI Postgres container)
  5. `python -B -m pytest -p no:cacheprovider -v` — verify `98 passed, 0 skipped` (both Tesseract and PostgreSQL tests must run and pass, not silently skip; assert `-rs` or minimum pass/zero-skip gate).

### B. Frontend CI (`.github/workflows/frontend-ci.yml`)
- **Triggers:** `push` and `pull_request` on `main` and `frontend` (with `paths` filter covering `frontend/**` and `.github/workflows/frontend-ci.yml`, plus `workflow_dispatch`).
- **Runner & Node:** `ubuntu-latest`, `actions/setup-node@v4` with Node `22` LTS (or `20`/`24`) and `cache: 'npm'`, `cache-dependency-path: frontend/package-lock.json`.
- **Steps (with `working-directory: frontend`):**
  1. `npm ci` (strictly uses `frontend/package-lock.json`).
  2. `npx tsc -p tsconfig.app.json --noEmit` (explicit TypeScript check).
  3. `npm run build` (`tsc -b && vite build` production bundle verification).
  4. Future: run `npm test` once a Vitest suite is added.

### C. Integration & Contract Verification (`.github/workflows/integration-ci.yml` or job in Backend CI)
- **API contract & OpenAPI check:** Cold-import `app.main` in a clean environment (`working-directory: backend`), generate `app.main.app.openapi()`, assert valid JSON schema, expected route count/critical paths (`/api/v1/health`, `/api/v1/documents/{document_id}/reports/{pdf,docx,excel}`), and probe `/api/v1/health` via `TestClient` or live `uvicorn`.
- **Independent buildability:** Keep `backend-ci.yml` and `frontend-ci.yml` as separate jobs/workflows with explicit `working-directory` (`backend` vs. `frontend`) so frontend and backend remain independently deployable and testable. (Note: when `paths` filters are used alongside required branch protection checks, use a lightweight `dorny/paths-filter` gate inside a single workflow or always-report job names so PRs touching only `backend/` don't hang waiting for a skipped `frontend-ci` check!)

### D. Recommended Branch Protection Rules (`main`)
- Require pull requests before merging into `main` (at least 1 approving review when collaborating).
- Require status checks to pass before merging (with strict up-to-date branch requirement):
  - `backend-ci` (Python compile, `pip check`, `pytest` including Postgres + Tesseract)
  - `frontend-ci` (`npm ci`, `tsc`, `vite build`)
  - `Vercel – highwayauthority` (optional/informational or required only for frontend changes; do **not** require `Vercel – nhai` until fixed or disconnected).
- Disallow force pushes and branch deletions on `main`.

---

## 9. Prioritized fixes

1. **P0 — Resolve the broken `Vercel – nhai` GitHub integration:**
   - Run `npx vercel inspect dpl_5YABF8PZkLrR2z6a8iKJDnMfuWds --logs` (after `npx vercel login` under `priyanshukaran25-5139`) to confirm the exact error in `nhai`.
   - Either delete/disconnect the duplicate `nhai` Vercel project from `karan-rajput872/NHAI` (keeping `highwayauthority`) **or** set `nhai`'s Root Directory to `frontend` and configure Vercel's Ignored Build Step (`git diff --quiet HEAD^ HEAD -- ./frontend`) so backend-only commits do not trigger failing frontend builds.
2. **P0 — Add GitHub Actions CI workflows (`backend-ci.yml` and `frontend-ci.yml`):**
   - Implement automated backend verification (with `postgres:16` service container + `tesseract-ocr` + `pip check` + `compileall` + `pytest` + OpenAPI smoke check) and frontend verification (`npm ci` + `tsc` + `npm run build`).
   - Note: Because `backend-ci` should pass completely, first commit/include the B2.1 lazy-renderer and cleanup fixes (once approved) so `main` stays green.
3. **P1 — Ensure zero silent skips in CI:**
   - Verify in the first CI run that both `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` and `test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d` execute (`98 passed, 0 skipped`) rather than skipping.
4. **P1 — Add explicit `"typecheck"` and `"lint"`/`"test"` scripts to `frontend/package.json`:**
   - Currently `frontend/package.json` only defines `dev`, `build`, and `preview`. Adding `"typecheck": "tsc -p tsconfig.app.json --noEmit"` (and later Vitest) improves CI clarity.
5. **P2 — Configure branch protection on `main`:**
   - Require `backend-ci` and `frontend-ci` status checks on PRs to `main` once workflows are green on `main`.

---

## 10. Exact files that would need changes (future implementation phase — not edited now)

| File / Resource | Change Needed in Next Phase |
|---|---|
| Vercel Project Settings (`priyanshukaran25-5139/nhai`) | External GitHub App / Vercel Dashboard change: inspect logs, then disconnect duplicate project or set `Root Directory = frontend` + Ignored Build Step |
| `.github/workflows/backend-ci.yml` *(new)* | Backend CI workflow (`python 3.12`, `tesseract-ocr`, `postgres:16`, `compileall`, `pip check`, `alembic`, `pytest`, OpenAPI check) |
| `.github/workflows/frontend-ci.yml` *(new)* | Frontend CI workflow (`node 22`, `npm ci`, `tsc`, `npm run build`) |
| `frontend/package.json` *(optional P1)* | Add explicit `"typecheck"` (and future `"test"`) npm scripts |
| GitHub Repo Settings (`main` branch protection) | Enable PR + required status checks for `backend-ci` and `frontend-ci` |
