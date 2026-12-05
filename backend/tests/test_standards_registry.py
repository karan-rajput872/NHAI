"""C2.1 tests: Standards Registry, edition preservation, gated verification, and deprecation."""

from pathlib import Path
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth


def _setup_standards_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    admin_enabled: bool = False,
    admin_token: str = "",
) -> TestClient:
    db_file = tmp_path / "standards_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("STANDARDS_ADMIN_VERIFICATION_ENABLED", "true" if admin_enabled else "false")
    monkeypatch.setenv("STANDARDS_ADMIN_TOKEN", admin_token)
    get_settings.cache_clear()

    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    def override_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def test_standards_register_lifecycle_editions_and_admin_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Standards default to SOURCE_UNVERIFIED, preserve multiple editions, and block public verification."""
    # 1. Default instance: verification disabled -> 403
    client_locked = _setup_standards_client(tmp_path, monkeypatch, admin_enabled=False, admin_token="")
    try:
        reg = client_locked.post(
            "/api/v1/standards",
            json={
                "source_code": "TEST-STD-2015-CL1",
                "authority": "TEST_AUTHORITY",
                "document_title": "Synthetic Test Engineering Spec (Test Fixture Only)",
                "document_code": "TEST-STD-001",
                "edition": "2015",
                "publication_year": 2015,
                "clause_reference": "Clause 1.1",
                "requirement_summary": "Test-only minimum width requirement.",
                "source_uri": "https://example.invalid/test-spec-2015",
            },
        )
        assert reg.status_code == 201
        s1 = reg.json()
        assert s1["verification_status"] == "SOURCE_UNVERIFIED"

        # Duplicate source_code -> 409
        dup = client_locked.post(
            "/api/v1/standards",
            json={
                "source_code": "TEST-STD-2015-CL1",
                "authority": "TEST_AUTHORITY",
                "document_title": "Duplicate",
                "document_code": "TEST-STD-001",
                "requirement_summary": "Duplicate",
            },
        )
        assert dup.status_code == 409

        # Second edition of same document_code coexists cleanly
        reg2 = client_locked.post(
            "/api/v1/standards",
            json={
                "source_code": "TEST-STD-2020-CL1",
                "authority": "TEST_AUTHORITY",
                "document_title": "Synthetic Test Engineering Spec (Test Fixture Only)",
                "document_code": "TEST-STD-001",
                "edition": "2020",
                "publication_year": 2020,
                "clause_reference": "Clause 1.1",
                "requirement_summary": "Updated test-only requirement.",
                "source_uri": "https://example.invalid/test-spec-2020",
            },
        )
        assert reg2.status_code == 201

        # Public verification is blocked (403) when disabled
        blocked = client_locked.post(
            f"/api/v1/standards/{s1['id']}/verify",
            json={"verifier_id": "eng-01", "verification_notes": "Attempted bypass"},
        )
        assert blocked.status_code == 403
    finally:
        get_settings.cache_clear()

    # 2. Admin gate enabled with secret token
    client_admin = _setup_standards_client(
        tmp_path, monkeypatch, admin_enabled=True, admin_token="test-admin-secret"
    )
    try:
        # Wrong token -> 403
        bad_tok = client_admin.post(
            f"/api/v1/standards/{s1['id']}/verify",
            headers={"X-Standards-Admin-Token": "wrong-token"},
            json={"verifier_id": "eng-01", "verification_notes": "Checking"},
        )
        assert bad_tok.status_code == 403

        # Valid token -> VERIFIED
        ok_ver = client_admin.post(
            f"/api/v1/standards/{s1['id']}/verify",
            headers={"X-Standards-Admin-Token": "test-admin-secret"},
            json={"verifier_id": "chief-eng-01", "verification_notes": "Verified against test fixture"},
        )
        assert ok_ver.status_code == 200
        assert ok_ver.json()["verification_status"] == "VERIFIED"
        assert ok_ver.json()["verified_by"] == "chief-eng-01"

        # Filter by verification_status=VERIFIED and edition=2015
        lst = client_admin.get("/api/v1/standards?verification_status=VERIFIED&edition=2015").json()
        assert lst["total_records"] == 1
        assert lst["items"][0]["id"] == s1["id"]

        # Substantive edit resets VERIFIED back to SOURCE_UNVERIFIED
        patched = client_admin.patch(
            f"/api/v1/standards/{s1['id']}",
            json={"requirement_summary": "Modified requirement text"},
        )
        assert patched.status_code == 200
        assert patched.json()["verification_status"] == "SOURCE_UNVERIFIED"

        # Missing provenance blocks VERIFIED transition (400)
        incomplete = client_admin.post(
            "/api/v1/standards",
            json={
                "source_code": "TEST-INCOMPLETE",
                "authority": "TEST",
                "document_title": "Incomplete Source",
                "document_code": "INC-1",
                "requirement_summary": "No edition or uri",
            },
        ).json()
        fail_ver = client_admin.post(
            f"/api/v1/standards/{incomplete['id']}/verify",
            headers={"X-Standards-Admin-Token": "test-admin-secret"},
            json={"verifier_id": "eng-01", "verification_notes": "Should fail"},
        )
        assert fail_ver.status_code == 400

        # Deprecate s1 -> DEPRECATED; cannot re-verify or patch afterwards
        dep = client_admin.post(
            f"/api/v1/standards/{s1['id']}/deprecate",
            headers={"X-Standards-Admin-Token": "test-admin-secret"},
            json={"reason": "Superseded by 2020 edition"},
        )
        assert dep.status_code == 200
        assert dep.json()["verification_status"] == "DEPRECATED"

        re_ver = client_admin.post(
            f"/api/v1/standards/{s1['id']}/verify",
            headers={"X-Standards-Admin-Token": "test-admin-secret"},
            json={"verifier_id": "eng-01", "verification_notes": "Cannot re-verify"},
        )
        assert re_ver.status_code == 400
    finally:
        get_settings.cache_clear()
