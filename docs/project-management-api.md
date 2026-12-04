# DPR Intelligence — Project Management & Multi-Document Validation API

## 1. Data Model & Relationship

- **`ProjectRecord` (`projects` table, `backend/app/models/project.py`):**
  - `id` (`String(36)` UUID PK), `name` (`String(200)` indexed), `description` (`Text`), `location` (`String(200)`), `highway_number` (`String(64)` indexed), `project_metadata` (`JSON`), `created_at`, `updated_at`.
- **Document Association (`documents.project_id`):**
  - Nullable `String(36)` foreign key referencing `projects.id` (`ondelete="SET NULL"`), enforcing single-project ownership per document.
  - Existing unassigned documents remain valid (`project_id = NULL`).
  - Deleting a project unassigns its documents (`project_id = NULL`) and preserves all uploaded files, pages, tables, entities, validation results, and observations.
  - Deleting a document cascades only that document's children and leaves the parent project intact.

## 2. Database Migration Strategy

`init_db()` (`backend/app/core/database.py`) runs `Base.metadata.create_all()` to create `projects`, then inspects `documents` columns via `sqlalchemy.inspect()`. If `project_id` is absent on an existing SQLite/SQL table, it executes a non-destructive `ALTER TABLE documents ADD COLUMN project_id VARCHAR(36) REFERENCES projects(id) ON DELETE SET NULL` and creates `ix_documents_project_id`. Existing rows are preserved with `project_id = NULL`.

## 3. Endpoints (`/api/v1/projects`)

| Method | Path | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/projects` | Create project | `201`, `422` |
| `GET` | `/api/v1/projects` | List projects (`page`, `page_size`, `search`) | `200` |
| `GET` | `/api/v1/projects/{project_id}` | Get project details & `document_count` | `200`, `400`, `404` |
| `PATCH` | `/api/v1/projects/{project_id}` | Update project metadata | `200`, `400`, `404`, `422` |
| `DELETE` | `/api/v1/projects/{project_id}` | Delete project safely (unassigns docs) | `200`, `400`, `404` |
| `GET` | `/api/v1/projects/{project_id}/documents` | List documents in project | `200`, `400`, `404` |
| `POST` | `/api/v1/projects/{project_id}/documents/{document_id}` | Associate document with project | `200`, `400`, `404`, `409` |
| `DELETE` | `/api/v1/projects/{project_id}/documents/{document_id}` | Unassign document from project | `200`, `400`, `404` |
| `POST` | `/api/v1/projects/{project_id}/validate` | Run project-scoped validation | `200`, `400`, `404` |

### Association Rules
- Associating a document already in the same project or another project returns `409 Conflict`.
- Removing an association for a document not belonging to that project returns `404 Not Found`.

## 4. Project-Level Validation Behavior

- `POST /api/v1/projects/{project_id}/validate` validates all documents in the project (or a selected subset via `related_document_ids`), returning `400` if the project has no documents or if any selected document is outside the project.
- `POST /api/v1/documents/{document_id}/validate` accepts optional `project_id` in `ValidationRunRequest`; if `project_id` is omitted and `related_document_ids` is empty while the document belongs to a project, peer documents in that project are automatically included.
