# Final Deployment Verification
- **GitHub:** Pushing verified frontend fixes + Phase 18 docs on top of `f83a301`.
- **Vercel:** Auto-deploys from `origin/main` (`https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`, protected behind Vercel SSO `302`).
- **Render:** Requires Manual Deploy of latest `main` with Start Command `python -m app.core.migrations --stamp && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
