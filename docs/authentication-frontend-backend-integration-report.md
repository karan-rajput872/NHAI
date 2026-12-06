# Frontend–Backend Authentication Integration Report

- **Auth Context:** `frontend/src/context/DprSessionContext.tsx` manages `INITIALIZING`, `AUTHENTICATED`, `GUEST`, `UNAUTHENTICATED`, `SESSION_EXPIRED`, and `AUTH_ERROR` states, startup refresh restoration, and guest auto-init fallback.
- **API Client:** `frontend/src/services/api.ts` attaches `Authorization: Bearer <token>` to `/api/v1` requests and retries `401` responses once after single-flight refresh.
- **UI Routes:** `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`, `/account` wired in `frontend/src/App.tsx`, `Sidebar.tsx`, and `Topbar.tsx`.
