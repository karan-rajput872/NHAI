"""Phase F tests for administrator-only user provisioning, role updates, and deactivation."""

from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.core.security import create_access_token
from app.main import create_app
from app.schemas.user import UserCreateRequest
from app.services.auth_service import create_user


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "users_test.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    test_settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        jwt_secret_key="test-jwt-secret-key-at-least-32-bytes-long",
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


def test_admin_only_user_management_and_role_boundaries(tmp_path: Path) -> None:
    client, engine, SessionFactory, test_settings = _create_isolated_client(tmp_path)
    try:
        with SessionFactory() as db:
            admin = create_user(db, UserCreateRequest(email="admin@nhai.gov.in", password="AdminPass!1", role="ADMIN"))
            eng = create_user(db, UserCreateRequest(email="eng@nhai.gov.in", password="EngPass!12", role="ENGINEER"))
            rev = create_user(db, UserCreateRequest(email="rev@nhai.gov.in", password="RevPass!12", role="REVIEWER"))

        admin_hdr = {"Authorization": f"Bearer {create_access_token(admin.id, settings=test_settings)[0]}"}
        eng_hdr = {"Authorization": f"Bearer {create_access_token(eng.id, settings=test_settings)[0]}"}
        rev_hdr = {"Authorization": f"Bearer {create_access_token(rev.id, settings=test_settings)[0]}"}

        # Non-admins cannot list, create, inspect, or update users (403)
        for hdr in (eng_hdr, rev_hdr):
            assert client.get("/api/v1/users", headers=hdr).status_code == 403
            assert (
                client.post(
                    "/api/v1/users",
                    headers=hdr,
                    json={"email": "new@nhai.gov.in", "password": "NewPass!123", "role": "ADMIN"},
                ).status_code
                == 403
            )
            assert client.patch(f"/api/v1/users/{eng.id}", headers=hdr, json={"role": "ADMIN"}).status_code == 403

        # Admin creates user, lists users, updates role & deactivates account
        create_res = client.post(
            "/api/v1/users",
            headers=admin_hdr,
            json={"email": "reviewer2@nhai.gov.in", "password": "Rev2Pass!12", "role": "REVIEWER", "full_name": "Rev 2"},
        )
        assert create_res.status_code == 201
        created_id = create_res.json()["id"]
        assert "hashed_password" not in create_res.json()

        list_res = client.get("/api/v1/users", headers=admin_hdr)
        assert list_res.status_code == 200
        assert list_res.json()["total_records"] == 4

        patch_res = client.patch(
            f"/api/v1/users/{created_id}",
            headers=admin_hdr,
            json={"role": "ENGINEER", "is_active": False},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["role"] == "ENGINEER"
        assert patch_res.json()["is_active"] is False

        # Deactivated user can no longer log in
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "reviewer2@nhai.gov.in", "password": "Rev2Pass!12"},
            ).status_code
            == 401
        )
    finally:
        engine.dispose()
