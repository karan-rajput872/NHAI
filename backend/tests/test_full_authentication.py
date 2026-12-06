"""Comprehensive Phase N authentication, Remember Me rotation, Google OIDC, recovery, and isolation tests."""

from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import Base, create_db_engine, get_db
from app.models.user import UserRecord
from app.services.auth_service import create_action_token
from app.main import create_app


def _setup_client(tmp_path: Path):
    db_url = f"sqlite:///{(tmp_path / 'full_auth.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    test_settings = Settings(
        app_env="test",
        database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp_uploads"),
        storage_quarantine_dir=str(tmp_path / "quarantine"),
        jwt_secret_key="full-auth-test-secret-key-at-least-32-chars",
        google_oauth_client_id="test-google-client-id.apps.googleusercontent.com",
        ocr_enabled=False,
    )
    app = create_app()

    def _override_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app), engine, test_settings


def test_registration_login_remember_me_rotation_and_reuse_detection(tmp_path: Path) -> None:
    client, engine, _settings = _setup_client(tmp_path)
    try:
        # 1. Register new user
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Priya Engineer",
                "email": "priya.auth@nhai.gov.in",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
                "accept_terms": True,
            },
        )
        assert reg.status_code == 201
        assert reg.json()["user"]["email"] == "priya.auth@nhai.gov.in"
        assert reg.json()["refresh_token"]

        # Duplicate email -> 409
        dup = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Priya Duplicate",
                "email": "priya.auth@nhai.gov.in",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
                "accept_terms": True,
            },
        )
        assert dup.status_code == 409

        # 2. Login with remember_me=True
        login = client.post(
            "/api/v1/auth/login",
            json={
                "email": "priya.auth@nhai.gov.in",
                "password": "StrongPassword123!",
                "remember_me": True,
            },
        )
        assert login.status_code == 200
        data = login.json()
        assert data["remember_me"] is True
        refresh_1 = data["refresh_token"]
        headers = {"Authorization": f"Bearer {data['access_token']}"}

        # 3. Rotate refresh token
        ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
        assert ref.status_code == 200
        refresh_2 = ref.json()["refresh_token"]
        assert refresh_2 != refresh_1

        # 4. Reuse detection: reusing refresh_1 revokes family & rejects refresh_2
        reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
        assert reuse.status_code == 401
        revoked_2 = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
        assert revoked_2.status_code == 401

        # 5. Profile update & sessions list
        prof = client.patch("/api/v1/auth/me", headers=headers, json={"full_name": "Priya Updated"})
        assert prof.status_code == 200
        assert prof.json()["full_name"] == "Priya Updated"
        assert client.get("/api/v1/admin/diagnostics", headers=headers).status_code == 403
    finally:
        engine.dispose()


def test_google_oidc_registration_linking_and_unlink_guard(tmp_path: Path) -> None:
    client, engine, _settings = _setup_client(tmp_path)
    try:
        mock_claims = {
            "sub": "google-sub-12345",
            "email": "google.eng@nhai.gov.in",
            "email_verified": True,
            "name": "Google Engineer",
        }
        with patch("app.api.routes.auth.verify_google_id_token", return_value=mock_claims):
            res1 = client.post(
                "/api/v1/auth/google",
                json={"id_token": "x" * 32, "remember_me": True},
            )
            assert res1.status_code == 200
            d1 = res1.json()
            assert d1["user"]["auth_provider"] == "google"
            assert d1["user"]["has_password"] is False
            assert d1["user"]["email_verified"] is True
            headers = {"Authorization": f"Bearer {d1['access_token']}"}

            # Cannot unlink Google when user has no password
            unlink_fail = client.delete("/api/v1/auth/google/link", headers=headers)
            assert unlink_fail.status_code == 400

            # Second Google login returns same user ID
            res2 = client.post(
                "/api/v1/auth/google",
                json={"id_token": "x" * 32, "remember_me": False},
            )
            assert res2.status_code == 200
            assert res2.json()["user"]["id"] == d1["user"]["id"]
    finally:
        engine.dispose()


def test_password_reset_email_verification_and_cross_user_isolation(tmp_path: Path) -> None:
    client, engine, _settings = _setup_client(tmp_path)
    try:
        reg_a = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "User A",
                "email": "usera@nhai.gov.in",
                "password": "PasswordAlpha123!",
                "confirm_password": "PasswordAlpha123!",
                "accept_terms": True,
            },
        )
        assert reg_a.status_code == 201
        user_a_id = reg_a.json()["user"]["id"]
        headers_a = {"Authorization": f"Bearer {reg_a.json()['access_token']}"}

        # User A creates a project
        proj = client.post(
            "/api/v1/projects",
            headers=headers_a,
            json={"name": "User A Private Project", "location": "Delhi", "highway_number": "NH-9"},
        )
        assert proj.status_code == 201
        pid = proj.json()["id"]

        # Guest cannot access User A's project
        guest = client.post("/api/v1/auth/guest")
        assert guest.status_code == 200
        headers_g = {"Authorization": f"Bearer {guest.json()['access_token']}"}
        assert client.get(f"/api/v1/projects/{pid}", headers=headers_g).status_code == 403

        # Forgot password + single-use reset token
        fp = client.post("/api/v1/auth/forgot-password", json={"email": "usera@nhai.gov.in"})
        assert fp.status_code == 200

        with Session(engine) as db:
            reset_tok = create_action_token(
                db, user_id=user_a_id, token_type="password_reset", ttl=timedelta(minutes=15)
            )
            verify_tok = create_action_token(
                db, user_id=user_a_id, token_type="email_verification", ttl=timedelta(hours=1)
            )

        ve = client.post("/api/v1/auth/verify-email", json={"token": verify_tok})
        assert ve.status_code == 200
        assert ve.json()["email_verified"] is True

        rp = client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": reset_tok,
                "new_password": "NewPasswordBeta456!",
                "confirm_password": "NewPasswordBeta456!",
            },
        )
        assert rp.status_code == 200

        # Single-use: second reset with same token fails
        rp2 = client.post(
            "/api/v1/auth/reset-password",
            json={
                "token": reset_tok,
                "new_password": "NewPasswordGamma789!",
                "confirm_password": "NewPasswordGamma789!",
            },
        )
        assert rp2.status_code == 400

        # Login with new password succeeds
        relogin = client.post(
            "/api/v1/auth/login",
            json={"email": "usera@nhai.gov.in", "password": "NewPasswordBeta456!", "remember_me": False},
        )
        assert relogin.status_code == 200
    finally:
        engine.dispose()


def test_cors_origin_normalization_preflight_and_error_headers(monkeypatch) -> None:
    from app.core.config import Settings, get_settings
    from app.main import _cors_headers_for_request, create_app

    # Normalization: whitespace, trailing slash, deduplication
    settings = Settings(
        cors_origins=" https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app/ , https://highwayauthority.vercel.app , https://highwayauthority.vercel.app/ ",
    )
    assert settings.cors_origin_list == [
        "https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app",
        "https://highwayauthority.vercel.app",
    ]

    # Reject path-containing origin
    with pytest.raises(ValueError, match="Invalid CORS origin"):
        Settings(cors_origins="https://highwayauthority.vercel.app/login")

    # Preflight verification on create_app()
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app,https://highwayauthority.vercel.app",
    )
    get_settings.cache_clear()
    try:
        cors_app = create_app()
        client = TestClient(cors_app)
        approved = "https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app"
        for path in [
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/auth/google",
            "/api/v1/auth/refresh",
            "/api/v1/projects",
            "/api/v1/documents/upload",
        ]:
            resp = client.options(
                path,
                headers={
                    "Origin": approved,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type,authorization",
                },
            )
            assert resp.status_code == 200
            assert resp.headers.get("access-control-allow-origin") == approved

        disallowed = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert disallowed.status_code == 400
        assert "access-control-allow-origin" not in disallowed.headers

        # Verify _cors_headers_for_request emits ACAO for approved origin and omits for unapproved
        class _DummyReq:
            def __init__(self, origin: str):
                self.headers = {"origin": origin}

        ok_headers = _cors_headers_for_request(_DummyReq(approved), get_settings())
        assert ok_headers["Access-Control-Allow-Origin"] == approved
        assert ok_headers["Vary"] == "Origin"
        bad_headers = _cors_headers_for_request(_DummyReq("https://evil.example.com"), get_settings())
        assert bad_headers == {}
    finally:
        get_settings.cache_clear()

