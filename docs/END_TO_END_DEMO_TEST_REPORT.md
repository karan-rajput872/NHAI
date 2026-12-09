# End-to-End Demo Test Report
- **Local `uvicorn` 2-Document E2E:** Verified Guest session (`200`), Project (`201`), 2x PDF upload (`201`), Download (`200`, cross-guest `403`), Extraction (`14` entities), Validation (`17` records), Observations (`5`), Risk Assess (`200`), and 6 export formats (`200`).
- **Live Render E2E:** Blocked on `POST /api/v1/auth/guest` (`500`) until Render executes `0010_phase_n_full_authentication`.
