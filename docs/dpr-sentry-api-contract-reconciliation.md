# DPR SENTRY — API Contract Reconciliation
Local OpenAPI (`97` paths) vs Live Render (`78` paths) shows `19` missing routes on Render (including `/auth/register`, `/auth/google`, `/auth/refresh`, `/auth/logout`, `/auth/guest`, `/health/live`, `/health/ready`, `/admin/diagnostics`). Redeploying `aba7284` to Render reconciles all 97 routes.
