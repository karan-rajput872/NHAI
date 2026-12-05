# API Offline Root-Cause Report

See also [phase-l-root-cause-analysis.md](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/docs/phase-l-root-cause-analysis.md).

## Summary
1. **Observed Symptom:** `API Offline`, `Backend API is unreachable`, `Unexpected token '<', "<!doctype "... is not valid JSON`.
2. **Root Cause:** Without `VITE_API_BASE_URL` baked into the Vite bundle, `API_BASE_URL` fell back to `'/api/v1'` on Vercel, hitting `frontend/vercel.json`'s SPA rewrite (`/(.*) -> /index.html`) and returning HTTP `200` `text/html`. `response.json()` threw `SyntaxError: Unexpected token '<'`, and `DprSessionContext` collapsed all health errors into `backendOnline = false`.
3. **Resolution:** Added `resolveApiBaseUrl`, `looksLikeHtmlPayload`, `parseJsonResponse`, and `classifyApiHealthState` in `frontend/src/services/apiUtils.ts` (`5 passed, 0 failed` unit tests).
