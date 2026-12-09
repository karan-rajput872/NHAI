# Authentication Recovery Report
All local Email/Password, Google OIDC, Remember Me, Refresh Rotation, Password Reset, Email Verification, and Guest Workspace (`POST /api/v1/auth/guest`) routes are verified (`155 passed`). Live Render `/auth/guest` remains `500` until Render deploys `f83a301`+ and executes `alembic upgrade head`.
