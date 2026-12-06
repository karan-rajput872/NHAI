# DPR SENTRY — Registration API Repair Report
`POST /api/v1/auth/register` exists locally (`RegisterRequest` -> `TokenResponse`, HTTP `201`) and matches `frontend/src/services/authService.ts` (`registerWithCredentials`). Live Render (`78` paths) returns `404 {"detail":"Not Found"}` until Render is redeployed to `aba7284` with migration `0010_phase_n_full_authentication`.
