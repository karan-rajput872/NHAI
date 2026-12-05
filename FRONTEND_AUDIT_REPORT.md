# Frontend Audit Report — DPR SENTRY (NHAI Innovation Hackathon 8.0)

**Audited Directory:** `NHAI/frontend` (`commit 777edc3`)  
**Audit Date:** 2026-12-03  
**Frontend Readiness Score:** **18 / 100**

---

## A. Existing Frontend Architecture

### 1. Framework, Libraries & Versions ([package.json](frontend/package.json))
- **UI Framework:** React `^18.3.1`, React DOM `^18.3.1`
- **Language:** TypeScript `^5.6.3` (`strict: true`, `noUnusedLocals: true`, `noUnusedParameters: true` in [tsconfig.app.json](frontend/tsconfig.app.json))
- **Build Tool:** Vite `^6.0.5` with `@vitejs/plugin-react` `^4.3.4` ([vite.config.ts](frontend/vite.config.ts))
- **Styling:** Tailwind CSS v4 (`tailwindcss` `^4.0.0`, `@tailwindcss/vite` `^4.0.0`) imported via `@import "tailwindcss";` in [index.css](frontend/src/index.css)
- **Icons:** `lucide-react` `^0.468.0`
- **Missing Architectural Libraries:** No client-side router (`react-router-dom`), no server-state/polling library (`@tanstack/react-query`), no global state store, no PDF renderer (`pdfjs-dist`), no data-grid/charting libraries, and no test/lint tooling (`vitest`, `testing-library`, `eslint`).
- **Installation Status:** `frontend/node_modules`, `frontend/dist`, and `frontend/.env` do **not** exist on disk (only [package-lock.json](frontend/package-lock.json) and [.env.example](frontend/.env.example) are present).

### 2. Directory Structure
```text
frontend/
├── .env.example                       # VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
├── index.html                         # Root HTML shell ("DPR Intelligence — NHAI Engineering Review")
├── package.json
├── package-lock.json
├── tsconfig.json
├── tsconfig.app.json
├── vite.config.ts                     # Port 5173, host: true
└── src/
    ├── main.tsx                       # React StrictMode mount
    ├── index.css                      # Tailwind v4 import
    ├── vite-env.d.ts
    ├── App.tsx                        # Root layout, state container, section switcher
    ├── types/document.ts              # HealthStatus, PageText, DocumentProcessResponse, NavSection
    ├── services/api.ts                # fetchHealth(), processDocument(file)
    └── components/
        ├── Sidebar.tsx                # Fixed-width left nav + API connection indicator
        ├── UploadSection.tsx          # PDF drag-and-drop / file picker & upload trigger
        ├── ProcessingStatus.tsx       # Document metadata cards & page-level raw text viewer
        └── ValidationPlaceholder.tsx  # Static placeholder card for future validation UI
```

### 3. Routing, State Management & API Layer
- **Routing:** None. [App.tsx](frontend/src/App.tsx#L20) switches views using `useState<NavSection>('overview')` (`'overview' | 'upload' | 'status' | 'validation'`). Browser URLs, deep-linking to projects/findings/pages, and back/forward navigation are unsupported.
- **State Management:** Local React `useState` in [App.tsx](frontend/src/App.tsx#L20-L30) (`health`, `backendOnline`, `healthError`, `isUploading`, `uploadError`, `processedDocs`, `selectedDocIndex`) and [UploadSection.tsx](frontend/src/components/UploadSection.tsx#L27-L30). All uploaded session results are lost on page reload.
- **API Layer:** [api.ts](frontend/src/services/api.ts) wraps native `fetch` against `VITE_API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`).

---

## B. Current Pages and Components

| Component / Module | File | Role | Interactivity |
| :--- | :--- | :--- | :--- |
| `App` | [App.tsx](frontend/src/App.tsx) | Shell layout (sidebar + top header + main workspace), health polling on mount, upload handler, KPI summary cards | Functional section switching, health re-check button |
| `Sidebar` | [Sidebar.tsx](frontend/src/components/Sidebar.tsx) | 4-item navigation menu (`Dashboard Overview`, `Upload DPR Documents`, `Processing & Text`, `Validation Results`) + live API status dot | Functional nav buttons |
| `UploadSection` | [UploadSection.tsx](frontend/src/components/UploadSection.tsx) | Drag-and-drop / file input for single PDF, client-side validation (`.pdf`, non-empty, `<= 25 MB`), submit button, error/success banners | Functional upload form |
| `ProcessingStatus` | [ProcessingStatus.tsx](frontend/src/components/ProcessingStatus.tsx) | Multi-doc `<select>` switcher, 3 metadata tiles (`Document Name`, `Total Pages`, `Extracted Characters`), scrollable `<pre>` list of per-page text | Functional doc selector & scroll |
| `ValidationPlaceholder` | [ValidationPlaceholder.tsx](frontend/src/components/ValidationPlaceholder.tsx) | Static notice explaining validation rules & evidence reports are planned for future phases | **Visual-only** (no controls) |

---

## C. Implemented Features

1. **Backend Health Monitoring:** Auto-checks `GET /api/v1/health` on mount ([App.tsx](frontend/src/App.tsx#L47-L49)), displays online/offline indicator in [Sidebar.tsx](frontend/src/components/Sidebar.tsx#L70-L90), shows warning banner when unreachable ([App.tsx](frontend/src/App.tsx#L104-L117)), and provides manual `"Check API Health"` refresh ([App.tsx](frontend/src/App.tsx#L93-L100)).
2. **Single-PDF Upload & Client Pre-Validation:** Supports drag-and-drop and file selection with extension (`.pdf`), empty-file (`size === 0`), and `25 MB` limit checks ([UploadSection.tsx](frontend/src/components/UploadSection.tsx#L32-L57)).
3. **Synchronous Upload State & Error Feedback:** Shows loading spinner (`"Processing PDF..."`), disables action buttons while uploading, and renders error or success alerts ([UploadSection.tsx](frontend/src/components/UploadSection.tsx#L142-L178)).
4. **Session Document Switcher & Page-Referenced Text Inspection:** Stores session uploads in memory, tracks total pages across session, lets users switch between processed PDFs, and renders page-by-page extracted plain text (`Page X of Y`, character count) ([ProcessingStatus.tsx](frontend/src/components/ProcessingStatus.tsx#L43-L109)).

---

## D. Incomplete Features

1. **Document Processing Status:** Only tracks binary in-flight upload (`isUploading: boolean`); lacks multi-stage pipeline tracking (Upload → Text/OCR → Table Parsing → Entity Extraction → Rule Validation), batch upload progress, and async job status polling.
2. **Evidence & Source-Document References:** Only displays raw text grouped by `page_number` in `<pre>` blocks; lacks an embedded PDF viewer, highlighted bounding boxes, table/cell references, and jump-to-page links from findings.
3. **Responsiveness & Layout:** [Sidebar.tsx](frontend/src/components/Sidebar.tsx#L33) has fixed `w-64 shrink-0` with no mobile collapse/drawer, and the top header lacks responsive wrapping.
4. **Branding Alignment:** UI labels still read `"DPR Intelligence"` and `"Foundation Prototype"` ([index.html](frontend/index.html#L6), [Sidebar.tsx](frontend/src/components/Sidebar.tsx#L41), [App.tsx](frontend/src/App.tsx#L89)) rather than **DPR SENTRY**.

---

## E. Mocked or Non-functional Features

- **Mocked Data:** None. There are no hardcoded mock findings or simulated API payloads.
- **Non-functional / Unimplemented Platform Features:**
  - **Validation Results:** [ValidationPlaceholder.tsx](frontend/src/components/ValidationPlaceholder.tsx) is a static placeholder card (`"Status: Foundation phase — validation engine not yet enabled"`).
  - **DPR Project Creation / Selection:** Not implemented (all uploads exist only in flat browser session memory).
  - **Extracted Engineering Information:** Not implemented (no structured display for chainages, road geometry, pavement design, bridges/culverts, traffic, or BOQ tables).
  - **Cross-Document Comparison:** Not implemented (can only view one document's raw text at a time).
  - **Technical Compliance Findings (IRC/MoRTH) & Severity Classification:** Not implemented.
  - **Review & Approval Workflow (Comments, Sign-off, Status Transitions):** Not implemented.
  - **Report Generation / Export (PDF/DOCX/Excel/JSON):** Not implemented.

---

## F. API Integration Status

| Frontend Function | Target Endpoint | Backend Match | Integration Status | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `fetchHealth()` ([api.ts](frontend/src/services/api.ts#L7-L13)) | `GET /api/v1/health` | Matches `HealthResponse` 1:1 | **Connected** | Missing loading indicator on manual re-check |
| `processDocument(file)` ([api.ts](frontend/src/services/api.ts#L15-L40)) | `POST /api/v1/documents/process` | Matches `DocumentProcessResponse` 1:1 | **Connected** | Assumes `errorBody.detail` is always a `string` |
| Project / DPR CRUD APIs | — | Not in backend | **Missing** | Needed for multi-volume DPR appraisals |
| Extraction / Validation / Evidence / Report APIs | — | Not in backend | **Missing** | Blocked on backend implementation |

---

## G. UI/UX Assessment

- **Visual Polish & Tone:** The slate/blue palette, crisp borders, `lucide-react` iconography, and clear semantic alert banners (`emerald`, `amber`, `rose`) fit a serious government engineering appraisal tool much better than flashy consumer themes.
- **Usability Gaps:**
  - **No split-pane document-to-finding workspace:** Appraising a 300-page highway DPR requires inspecting findings alongside the original PDF page/table, rather than scrolling through plain `<pre>` dumps.
  - **No search/filter in text viewer:** `ProcessingStatus` renders up to hundreds of pages in a single `480px`-tall scrollable container with no page jump, keyword search, or empty-page filter.
  - **Mobile/Tablet breakage:** Fixed `256px` sidebar crowds small viewports.
  - **Missing user affordances:** Cannot remove/clear a selected file, cancel an upload, see upload percentage, or delete a document from the session list.

---

## H. Technical Issues

1. **Dependencies Not Installed (`node_modules` missing):** TypeScript compilation (`tsc -b`) and Vite build (`vite build`) could not be executed without installing packages; runtime browser behavior could not be executed in this audit.
2. **Error Payload Type Bug (`api.ts:29-31`):** `const errorBody = (await response.json()) as { detail?: string };` assumes FastAPI `detail` is always a string. HTTP `422` validation errors from FastAPI return `detail` as an array of Pydantic error objects, which would cause React to render `[object Object]` or throw if passed as a string child.
3. **File Input Re-Selection Bug (`UploadSection.tsx:109-116`):** `handleFileChange` does not reset `event.target.value = ''`, preventing re-selecting the same filename after an error or file edit.
4. **Drag-and-Drop Not Locked During Upload (`UploadSection.tsx:89-94`):** While the `"Choose PDF File"` and `"Process Document"` buttons are disabled when `isUploading === true`, dropping a new file on the dropzone still executes `validateAndSelect()` and mutates `selectedFile` mid-request.
5. **Stale Success Banner (`UploadSection.tsx:170-178`):** `lastResult` remains tied to `processedDocs[0]`, so selecting a new file still displays the `"Successfully extracted ..."` banner for the previous file until the new upload starts or fails.
6. **Hardcoded Upload Limit (`UploadSection.tsx:11`):** `MAX_CLIENT_SIZE_MB = 25` is hardcoded independently of backend `Settings.max_upload_size_mb`.
7. **Unbounded DOM Rendering for Large DPRs (`ProcessingStatus.tsx:92-108`):** Rendering all pages simultaneously as `<pre>` blocks without virtualization or pagination will degrade browser performance on 300–1,000+ page DPR PDFs.
8. **No `AbortController` / Request Timeout (`api.ts:8, 21`):** Long-running PDF uploads or offline backend checks cannot be cancelled on unmount or user cancellation.

---

## I. Missing Screens and Workflows

1. **Project / DPR Portfolio Dashboard:** Create/open DPR projects (NH number, corridor, state, consultant, stretch chainage, project mode EPC/HAM/BOT), track appraisal status, and manage multi-volume PDFs (Main Report, BOQ, Schedules, Drawings).
2. **Ingestion & Extraction Review Workspace:** Pipeline stage tracker (OCR, tables, entities) + structured cards/tables for extracted highway parameters, BOQ items, pavement design, and structures.
3. **Validation & Compliance Findings Workbench:** Filterable findings table by severity (`Critical`, `High`, `Medium`, `Low`), category (BOQ Math, Cross-Document Mismatch, IRC/MoRTH Compliance, Completeness), and validation status.
4. **Side-by-Side Evidence & PDF Inspector:** Split view pairing a finding/observation with an embedded PDF page viewer (`pdfjs-dist`) highlighting the exact page, table, or drawing reference.
5. **Cross-Document Comparison View:** Matrix comparing key values across DPR volumes (e.g., Executive Summary length/cost vs. Schedule A vs. BOQ total).
6. **Review, Approval & Export Center:** Engineer comment/override/sign-off workflow and downloadable appraisal reports (PDF, DOCX, Excel BOQ audit, JSON).

---

## J. Frontend Readiness Score

**18 / 100**

*Justification:* The TypeScript/React/Tailwind v4 project structure is clean, strongly typed, and wired to the two existing backend endpoints (`/health`, `/documents/process`). However, `node_modules` is not installed, there is no router or persistent state, 90%+ of DPR SENTRY workflows are missing or represented by a single placeholder card, and the current UI architecture (single-state root + flat `<pre>` viewer) cannot scale to multi-document DPR appraisal without refactoring.

---

## Prioritized Development Roadmap

### P0 — Critical (Stabilize Base & Enable Architecture)
1. **Verify Build & Fix Existing Bugs:** Install dependencies (`npm install`), verify `npm run build`, fix non-string FastAPI `detail` error parsing in [api.ts](frontend/src/services/api.ts#L29-L36), lock dropzone during upload, reset `<input type="file">` value, and fix stale `lastResult` banner in [UploadSection.tsx](frontend/src/components/UploadSection.tsx).
2. **Add Client Routing & Server-State Layer:** Integrate `react-router-dom` (project-scoped routes `/projects`, `/projects/:id/documents`, `/projects/:id/findings`, `/projects/:id/reports`) and `@tanstack/react-query` for caching and async job polling.
3. **Make Layout Responsive & Update Branding:** Make [Sidebar.tsx](frontend/src/components/Sidebar.tsx) collapsible with a mobile drawer and update branding to **DPR SENTRY**.

### P1 — High Priority (Core DPR SENTRY Workflows)
4. **Project & Multi-Document Upload Flow:** Build DPR Project creation/list screen and multi-file volume uploader (tagging Main Report, BOQ, Technical Schedules, Drawings) with per-file upload/processing status.
5. **Structured Extraction Views:** Build structured panels/tables for extracted DPR metadata, pavement design, structures, schedules, and BOQ line items.
6. **Validation Findings & Severity Dashboard:** Replace [ValidationPlaceholder.tsx](frontend/src/components/ValidationPlaceholder.tsx) with severity summary KPIs, category/severity filters, and findings list.
7. **Evidence Inspector (Split-Pane PDF Viewer):** Integrate `pdfjs-dist` so clicking any finding or extracted field jumps directly to the cited document and page number.

### P2 — Medium Priority (Appraisal Workflow & Reporting)
8. **Cross-Document Consistency View:** Side-by-side comparison cards highlighting discrepancies across DPR volumes and BOQ arithmetic errors.
9. **Report Generation & Export UI:** Add export controls for Executive Appraisal Report (PDF/DOCX), BOQ Audit Sheet (CSV/XLSX), and JSON export.
10. **Engineer Review & Sign-Off Controls:** Allow reviewers to mark findings (`Confirmed`, `False Positive`, `Resolved`), add technical remarks, and record appraisal decisions.
11. **Virtualization & Search:** Paginate or virtualize the page-text inspector for 500+ page DPRs and add keyword search + page jump.

### P3 — Future Enhancements
12. **Role-Based Auth & Audit Trail Views:** Login/SSO screen, reviewer role permissions, and historical appraisal comparison across DPR revisions.
13. **Frontend Automated Testing:** Add Vitest + React Testing Library unit/integration tests and Playwright end-to-end tests.
