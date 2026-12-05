# Phase I — API Contract (`backend/app/api/routes/reviews.py`)

All endpoints require JWT authentication (`get_current_active_user`) and enforce project-level isolation via `require_project_access`.

| Method | Path | Authorization | Success | Key Error Codes |
|---|---|---|---|---|
| `POST` | `/api/v1/projects/{project_id}/reviews` | Project read access (`ADMIN`, owner `ENGINEER`, member `REVIEWER`) | `201 Created` | `400`, `401`, `403`, `404`, `409` (duplicate fingerprint) |
| `GET` | `/api/v1/projects/{project_id}/reviews` | Project read access | `200 OK` | `400`, `401`, `403`, `404` |
| `GET` | `/api/v1/projects/{project_id}/reviews/summary` | Project read access | `200 OK` | `400`, `401`, `403`, `404` |
| `GET` | `/api/v1/reviews/{review_id}` | `require_project_access(review.project_id)` | `200 OK` | `400`, `401`, `403`, `404` |
| `POST` | `/api/v1/reviews/{review_id}/actions` | State-machine role check (`ACCEPT`/`REJECT`/`REQUEST_CORRECTION`/`REOPEN`: `ADMIN` or member `REVIEWER`; `START_REVIEW`/`DEFER`/`MARK_RESOLVED`: also owner `ENGINEER`) | `200 OK` | `400`, `401`, `403`, `404`, `409` (invalid transition / stale `version`), `422` (missing justification) |
| `PATCH` | `/api/v1/reviews/{review_id}/assignment` | `ADMIN` or owner `ENGINEER` (`REVIEWER` -> `403`) | `200 OK` | `400` (ineligible assignee), `401`, `403`, `404`, `409` (stale `version`) |
| `GET` | `/api/v1/reviews/{review_id}/history` | `require_project_access(review.project_id)` | `200 OK` | `400`, `401`, `403`, `404` |
