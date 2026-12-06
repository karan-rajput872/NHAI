# Final Hackathon Demo Checklist

| Step | Expected Output | Verified Status |
|---|---|---|
| 1. Start local backend with clean SQLite + `DOCUMENT_STORAGE_BACKEND=local` | `GET /api/v1/health` -> `200 OK` | `VERIFIED` (local) / `200 OK` (Render) |
| 2. Guest session auto-init | `POST /api/v1/auth/guest` -> `200 OK`, isolated `ENGINEER` token | `VERIFIED` (local E2E) / `BLOCKED` on Render (`404`) |
| 3. Create DPR project | `POST /api/v1/projects` -> `201 Created` | `VERIFIED` (local E2E) |
| 4. Upload 2 DPR PDFs | `POST /api/v1/documents` -> `201 Created`, files stored & metadata persisted | `VERIFIED` (local E2E, synthetic PDFs) |
| 5. Download stored PDF | `GET /api/v1/documents/{id}/download` -> `200 OK`, cross-guest `403` | `VERIFIED` (local E2E) / `BLOCKED` on Render (`404`) |
| 6. Structured extraction | `POST /api/v1/projects/{id}/extract` -> `14` entities with provenance | `VERIFIED` (local E2E) / `BLOCKED` on Render (`404`) |
| 7. Validation & Cross-doc comparison | `POST /api/v1/projects/{id}/validate` -> `17` records | `VERIFIED` (local E2E) |
| 8. Observations & Risk | `observations/generate` (`5` obs) + `risks/assess` -> `200 OK` | `VERIFIED` (local E2E) |
| 9. Export PDF/DOCX/XLSX/JSON | All 6 document & risk-register export endpoints -> `200 OK` | `VERIFIED` (local E2E) |
| 10. Real Chrome browser UI walkthrough | Visual + DevTools verification | `NOT EXECUTED` (Chrome `DevToolsActivePort` unavailable) |
