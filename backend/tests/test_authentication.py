"""Phase F Gate 2 tests for Argon2id password security, JWT validation, login, and /auth/me."""

from pathlib import Path
from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.core.security import create_access_token, hash_password, verify_password
from app.main import create_app
from app.models.user import UserRecord
from app.schemas.user import UserCreateRequest
from app.services.auth_service import create_user


def _create_isolated_auth_client(tmp_path: Path):
    db_path = tmp_path / "auth_test.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    test_settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        jwt_secret_key="test-jwt-secret-key-at-least-32-bytes-long",
        jwt_algorithm="HS256",
        access_token_expire_minutes=30,
    )

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app), engine, SessionFactory, test_settings


def test_password_hashing_and_verification() -> None:
    pw = "NHAI_Secure_Pass_2026!"
    hashed = hash_password(pw)
    assert hashed != pw
    assert hashed.startswith("$argon2")
    assert verify_password(pw, hashed) is True
    assert verify_password("WrongPassword123", hashed) is False


def test_production_rejects_missing_or_weak_jwt_secret() -> None:
    with pytest.raises(ValueError):
        Settings(app_env="production", cors_origins="https://dpr.nhai.gov.in", jwt_secret_key="")
    with pytest.raises(ValueError):
        Settings(app_env="production", cors_origins="https://dpr.nhai.gov.in", jwt_secret_key="short")


def test_login_and_jwt_validation_edge_cases(tmp_path: Path) -> None:
    client, engine, SessionFactory, test_settings = _create_isolated_auth_client(tmp_path)
    try:
        with SessionFactory() as db:
            eng_user = create_user(
                db,
                UserCreateRequest(
                    email="Engineer.One@nhai.gov.in",
                    password="StrongPassword!1",
                    full_name="Engineer One",
                    role="ENGINEER",
                ),
            )
            inactive_user = create_user(
                db,
                UserCreateRequest(
                    email="inactive@nhai.gov.in",
                    password="StrongPassword!2",
                    role="REVIEWER",
                    is_active=False,
                ),
            )

        # Login with mixed-case email succeeds
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "engineer.one@nhai.gov.in", "password": "StrongPassword!1"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["token_type"] == "bearer"
        assert "hashed_password" not in body["user"]
        token = body["access_token"]

        # /auth/me succeeds with valid token
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "engineer.one@nhai.gov.in"
        assert me.json()["role"] == "ENGINEER"
        assert "hashed_password" not in me.json()

        # Wrong password & nonexistent email return 401
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "engineer.one@nhai.gov.in", "password": "WrongPassword!"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "nobody@nhai.gov.in", "password": "StrongPassword!1"},
            ).status_code
            == 401
        )

        # Inactive user login & token rejected
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "inactive@nhai.gov.in", "password": "StrongPassword!2"},
            ).status_code
            == 401
        )
        inactive_tok, _ = create_access_token(inactive_user.id, settings=test_settings)
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {inactive_tok}"}).status_code == 401

        # Missing, malformed, invalid signature, expired, and alg=none tokens rejected with 401
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

        bad_sig = jwt.encode(
            {"sub": eng_user.id, "iat": 1700000000, "exp": 9999999999},
            "wrong-secret-key-wrong-secret-key",
            algorithm="HS256",
        )
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bad_sig}"}).status_code == 401

        expired_tok, _ = create_access_token(eng_user.id, settings=test_settings, expires_minutes=-5)
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401

        none_alg = jwt.encode({"sub": eng_user.id, "iat": 1700000000, "exp": 9999999999}, None, algorithm="none")
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {none_alg}"}).status_code == 401

        # Nonexistent user subject rejected
        ghost_tok, _ = create_access_token("00000000-0000-0000-0000-000000000099", settings=test_settings)
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ghost_tok}"}).status_code == 401
    finally:
        engine.dispose()
