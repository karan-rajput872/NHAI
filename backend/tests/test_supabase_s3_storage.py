"""Comprehensive tests for Supabase S3-compatible object storage integration."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

from botocore.exceptions import ClientError, ReadTimeoutError
from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.config_check import validate_configuration
from app.core.database import Base, create_db_engine, get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord
from app.services.object_storage_service import (
    ObjectNotFoundError,
    ObjectStorageError,
    ObjectStorageUnavailableError,
    SupabaseS3StorageAdapter,
    build_safe_object_key,
    validate_object_key,
)


def _make_valid_pdf_bytes(text: str = "NHAI DPR Chainage km 10+000 to km 20+000") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    buf = doc.tobytes()
    doc.close()
    return buf


class _InMemoryS3Client:
    """Thread-safe in-memory fake boto3 S3 client for deterministic local testing."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], dict] = {}
        self.fail_on_upload: Exception | None = None
        self.fail_on_get: Exception | None = None
        self.fail_on_delete: Exception | None = None
        self.fail_on_head_bucket: Exception | None = None

    def upload_file(self, filename: str, bucket: str, key: str, ExtraArgs=None) -> None:
        if self.fail_on_upload is not None:
            raise self.fail_on_upload
        data = Path(filename).read_bytes()
        self.objects[(bucket, key)] = {
            "body": data,
            "content_type": (ExtraArgs or {}).get("ContentType", "application/pdf"),
            "etag": '"fake-etag-123"',
        }

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str = "application/pdf") -> dict:
        if self.fail_on_upload is not None:
            raise self.fail_on_upload
        self.objects[(Bucket, Key)] = {
            "body": Body,
            "content_type": ContentType,
            "etag": '"fake-etag-123"',
        }
        return {"ETag": '"fake-etag-123"'}

    def head_object(self, Bucket: str, Key: str) -> dict:
        obj = self.objects.get((Bucket, Key))
        if obj is None:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "Not Found"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "HeadObject",
            )
        return {
            "ContentLength": len(obj["body"]),
            "ContentType": obj["content_type"],
            "ETag": obj["etag"],
        }

    def get_object(self, Bucket: str, Key: str) -> dict:
        if self.fail_on_get is not None:
            raise self.fail_on_get
        obj = self.objects.get((Bucket, Key))
        if obj is None:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "NoSuchKey"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
                "GetObject",
            )
        return {"Body": io.BytesIO(obj["body"]), "ContentType": obj["content_type"]}

    def delete_object(self, Bucket: str, Key: str) -> dict:
        if self.fail_on_delete is not None:
            raise self.fail_on_delete
        self.objects.pop((Bucket, Key), None)
        return {}

    def generate_presigned_url(self, ClientMethod: str, Params: dict, ExpiresIn: int) -> str:
        return f"https://jdgnhozakfebtezalotd.storage.supabase.co/storage/v1/s3/{Params['Bucket']}/{Params['Key']}?X-Amz-Expires={ExpiresIn}"

    def head_bucket(self, Bucket: str) -> dict:
        if self.fail_on_head_bucket is not None:
            raise self.fail_on_head_bucket
        return {}


def _build_test_context(tmp_path: Path, monkeypatch, fake_s3: _InMemoryS3Client):
    db_path = tmp_path / "s3_test.db"
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp"
    upload_dir.mkdir()
    temp_dir.mkdir()

    monkeypatch.setenv("DOCUMENT_STORAGE_BACKEND", "supabase_s3")
    monkeypatch.setenv("SUPABASE_S3_ENDPOINT", "https://jdgnhozakfebtezalotd.storage.supabase.co/storage/v1/s3")
    monkeypatch.setenv("SUPABASE_S3_REGION", "ap-northeast-1")
    monkeypatch.setenv("SUPABASE_S3_BUCKET", "dpr-sentry-documents")
    monkeypatch.setenv("SUPABASE_S3_ACCESS_KEY_ID", "test-access-key-id")
    monkeypatch.setenv("SUPABASE_S3_SECRET_ACCESS_KEY", "test-secret-access-key")
    monkeypatch.setenv("UPLOAD_STORAGE_DIR", str(upload_dir))
    monkeypatch.setenv("TEMP_UPLOAD_DIR", str(temp_dir))
    monkeypatch.setenv("OCR_ENABLED", "false")
    get_settings.cache_clear()

    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        with Session(engine) as session:
            yield session

    adapter = SupabaseS3StorageAdapter(
        endpoint_url="https://jdgnhozakfebtezalotd.storage.supabase.co/storage/v1/s3",
        region_name="ap-northeast-1",
        bucket="dpr-sentry-documents",
        access_key_id="test-access-key-id",
        secret_access_key="test-secret-access-key",
        client=fake_s3,
    )
    app = create_app()
    app.dependency_overrides[get_db] = _override_get_db
    return app, engine, upload_dir, adapter


def test_supabase_s3_config_validation_and_masking() -> None:
    with pytest.raises(ValueError, match="SUPABASE_S3_SECRET_ACCESS_KEY"):
        Settings(
            document_storage_backend="supabase_s3",
            supabase_s3_endpoint="https://jdgnhozakfebtezalotd.storage.supabase.co/storage/v1/s3",
            supabase_s3_region="ap-northeast-1",
            supabase_s3_bucket="dpr-sentry-documents",
            supabase_s3_access_key_id="abc",
            supabase_s3_secret_access_key="",
        )

    valid = Settings(
        document_storage_backend="supabase_s3",
        supabase_s3_endpoint="https://jdgnhozakfebtezalotd.storage.supabase.co/storage/v1/s3",
        supabase_s3_region="ap-northeast-1",
        supabase_s3_bucket="dpr-sentry-documents",
        supabase_s3_access_key_id="super-secret-key-id",
        supabase_s3_secret_access_key="super-secret-access-key",
    )
    report = validate_configuration(valid)
    assert report["valid"] is True
    assert report["summary"]["document_storage_backend"] == "supabase_s3"
    assert "super-secret" not in str(report)

    key = build_safe_object_key("11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222")
    assert key.startswith("documents/22222222-2222-2222-2222-222222222222/11111111-1111-1111-1111-111111111111/")
    with pytest.raises(ObjectStorageError):
        validate_object_key("../escape.pdf")


def test_supabase_s3_upload_download_delete_duplicate_and_isolation(tmp_path: Path, monkeypatch) -> None:
    fake_s3 = _InMemoryS3Client()
    app, engine, upload_dir, adapter = _build_test_context(tmp_path, monkeypatch, fake_s3)
    try:
        with Session(engine) as db:
            u1 = UserRecord(
                id="user-1",
                email="eng1@nhai.gov.in",
                full_name="Engineer One",
                hashed_password=hash_password("StrongPass123!"),
                role="ENGINEER",
                is_active=True,
                has_password=True,
                auth_provider="local",
                email_verified=True,
                is_guest=False,
            )
            u2 = UserRecord(
                id="user-2",
                email="eng2@nhai.gov.in",
                full_name="Engineer Two",
                hashed_password=hash_password("StrongPass123!"),
                role="ENGINEER",
                is_active=True,
                has_password=True,
                auth_provider="local",
                email_verified=True,
                is_guest=False,
            )
            p1 = ProjectRecord(id="22222222-2222-2222-2222-222222222222", name="NH-48 Corridor", owner_user_id="user-1")
            db.add_all([u1, u2])
            db.flush()
            db.add(p1)
            db.commit()

        tok1, _ = create_access_token("user-1", settings=get_settings())
        tok2, _ = create_access_token("user-2", settings=get_settings())
        h1 = {"Authorization": f"Bearer {tok1}"}
        h2 = {"Authorization": f"Bearer {tok2}"}
        pdf_bytes = _make_valid_pdf_bytes()

        with (
            patch("app.api.routes.documents.get_object_storage_adapter", return_value=adapter),
            patch("app.api.routes.health.get_object_storage_adapter", return_value=adapter),
        ):
            client = TestClient(app)

            # Unauthorized upload rejected
            unauth = client.post(
                "/api/v1/documents",
                files={"file": ("dpr.pdf", pdf_bytes, "application/pdf")},
            )
            assert unauth.status_code == 401

            # Invalid file rejected
            bad_ext = client.post(
                "/api/v1/documents",
                headers=h1,
                files={"file": ("evil.txt", b"not a pdf", "text/plain")},
            )
            assert bad_ext.status_code == 400

            # Oversized file rejected (413)
            monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
            get_settings.cache_clear()
            oversized = client.post(
                "/api/v1/documents",
                headers=h1,
                files={"file": ("huge.pdf", b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 64)), "application/pdf")},
            )
            assert oversized.status_code == 413
            monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "25")
            get_settings.cache_clear()

            # Valid upload succeeds, stored in S3 (not permanent local upload_dir)
            up1 = client.post(
                "/api/v1/documents",
                headers=h1,
                data={"project_id": "22222222-2222-2222-2222-222222222222", "document_type": "report"},
                files={"file": ("dpr_volume_1.pdf", pdf_bytes, "application/pdf")},
            )
            assert up1.status_code == 201
            doc1_id = up1.json()["id"]
            assert list(upload_dir.glob("*.pdf")) == []
            assert len(fake_s3.objects) == 1

            # Duplicate original filename gets a distinct unpredictable object key
            up2 = client.post(
                "/api/v1/documents",
                headers=h1,
                data={"project_id": "22222222-2222-2222-2222-222222222222", "document_type": "report"},
                files={"file": ("dpr_volume_1.pdf", pdf_bytes, "application/pdf")},
            )
            assert up2.status_code == 201
            doc2_id = up2.json()["id"]
            assert doc1_id != doc2_id
            assert len(fake_s3.objects) == 2

            # Cross-user download & delete rejected (403)
            cross_dl = client.get(f"/api/v1/documents/{doc1_id}/download", headers=h2)
            assert cross_dl.status_code == 403
            cross_del = client.delete(f"/api/v1/documents/{doc1_id}", headers=h2)
            assert cross_del.status_code == 403

            # Owner stream download + signed URL work
            dl_stream = client.get(f"/api/v1/documents/{doc1_id}/download", headers=h1)
            assert dl_stream.status_code == 200
            assert dl_stream.content == pdf_bytes
            dl_signed = client.get(f"/api/v1/documents/{doc1_id}/download?mode=signed_url", headers=h1)
            assert dl_signed.status_code == 200
            assert "X-Amz-Expires=300" in dl_signed.json()["download_url"]

            # Health readiness passes with S3 connectivity
            ready = client.get("/api/v1/health/ready")
            assert ready.status_code == 200
            assert ready.json()["dependencies"]["storage"] == "available"

            # Owner delete removes DB record and S3 object
            deleted = client.delete(f"/api/v1/documents/{doc1_id}", headers=h1)
            assert deleted.status_code == 200
            assert len(fake_s3.objects) == 1

            # Legacy local document compatibility while S3 backend is active
            legacy_id = "33333333-3333-3333-3333-333333333333"
            (upload_dir / f"{legacy_id}.pdf").write_bytes(pdf_bytes)
            with Session(engine) as db:
                db.add(
                    DocumentRecord(
                        id=legacy_id,
                        project_id="22222222-2222-2222-2222-222222222222",
                        owner_user_id="user-1",
                        original_filename="legacy.pdf",
                        storage_filename=f"{legacy_id}.pdf",
                        document_type="report",
                        file_size_bytes=len(pdf_bytes),
                        mime_type="application/pdf",
                        status="completed",
                    )
                )
                db.commit()
            legacy_dl = client.get(f"/api/v1/documents/{legacy_id}/download", headers=h1)
            assert legacy_dl.status_code == 200
            assert legacy_dl.content == pdf_bytes
    finally:
        get_settings.cache_clear()
        engine.dispose()


def test_supabase_s3_failures_and_db_rollback_cleanup(tmp_path: Path, monkeypatch) -> None:
    fake_s3 = _InMemoryS3Client()
    app, engine, _upload_dir, adapter = _build_test_context(tmp_path, monkeypatch, fake_s3)
    try:
        with Session(engine) as db:
            db.add(
                UserRecord(
                    id="user-1",
                    email="eng1@nhai.gov.in",
                    full_name="Engineer One",
                    hashed_password=hash_password("StrongPass123!"),
                    role="ENGINEER",
                    is_active=True,
                    has_password=True,
                    auth_provider="local",
                    email_verified=True,
                    is_guest=False,
                )
            )
            db.commit()

        tok1, _ = create_access_token("user-1", settings=get_settings())
        h1 = {"Authorization": f"Bearer {tok1}"}
        pdf_bytes = _make_valid_pdf_bytes()
        client = TestClient(app)

        with patch("app.api.routes.documents.get_object_storage_adapter", return_value=adapter):
            # Storage timeout -> 503 and no DB record
            fake_s3.fail_on_upload = ReadTimeoutError(endpoint_url="https://example.supabase.co")
            timeout_resp = client.post(
                "/api/v1/documents",
                headers=h1,
                files={"file": ("timeout.pdf", pdf_bytes, "application/pdf")},
            )
            assert timeout_resp.status_code == 503
            with Session(engine) as db:
                assert db.query(DocumentRecord).count() == 0

            # DB metadata commit failure -> rolls back uploaded S3 object
            fake_s3.fail_on_upload = None
            with patch("sqlalchemy.orm.Session.commit", side_effect=SQLAlchemyError("db write failed")):
                db_fail_resp = client.post(
                    "/api/v1/documents",
                    headers=h1,
                    files={"file": ("dbfail.pdf", pdf_bytes, "application/pdf")},
                )
                assert db_fail_resp.status_code == 500
            assert len(fake_s3.objects) == 0
    finally:
        get_settings.cache_clear()
        engine.dispose()
