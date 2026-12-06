"""S3-compatible object storage adapter for Supabase Storage."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
import hashlib
import logging
from pathlib import Path
import re
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, ConnectTimeoutError, EndpointConnectionError, ReadTimeoutError

from app.core.config import Settings
from app.services.storage_service import StorageError

logger = logging.getLogger(__name__)

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ObjectStorageError(StorageError):
    """Base error for S3-compatible object storage failures."""


class ObjectStorageUnavailableError(ObjectStorageError):
    """Raised on network timeouts, connection failures, or transient 5xx storage errors."""


class ObjectNotFoundError(ObjectStorageError):
    """Raised when a requested object key does not exist in object storage."""


def compute_file_sha256(source_path: Path) -> str:
    """Compute hex SHA-256 checksum of a file in bounded chunks."""
    digest = hashlib.sha256()
    with source_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_safe_object_key(document_id: str, project_id: str | None = None) -> str:
    """Generate an unpredictable, collision-resistant object key without user-controlled paths."""
    doc_part = str(uuid.UUID(document_id))
    proj_part = "workspace"
    if project_id and _SAFE_SEGMENT_RE.fullmatch(project_id.strip()):
        proj_part = project_id.strip()
    random_nonce = uuid.uuid4().hex
    return f"documents/{proj_part}/{doc_part}/{random_nonce}.pdf"


def validate_object_key(object_key: str) -> str:
    """Reject empty or traversal-prone object keys."""
    cleaned = (object_key or "").strip()
    if (
        not cleaned
        or cleaned.startswith("/")
        or "\\" in cleaned
        or ".." in cleaned.split("/")
    ):
        raise ObjectStorageError("Invalid object storage key.")
    return cleaned


def _is_not_found_client_error(exc: ClientError) -> bool:
    code = str(exc.response.get("Error", {}).get("Code", "")).strip()
    status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    return code in {"404", "NoSuchKey", "NotFound", "NoSuchBucket"} or status_code == 404


def _translate_s3_error(exc: Exception, operation: str, object_key: str | None = None) -> ObjectStorageError:
    if isinstance(exc, ObjectStorageError):
        return exc
    if isinstance(exc, ClientError):
        if _is_not_found_client_error(exc):
            return ObjectNotFoundError(f"Stored object not found during {operation}.")
        status_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if status_code and int(status_code) >= 500:
            return ObjectStorageUnavailableError(f"Object storage service error during {operation}.")
        return ObjectStorageError(f"Object storage rejected {operation}.")
    if isinstance(exc, (ConnectTimeoutError, ReadTimeoutError, EndpointConnectionError, TimeoutError, BotoCoreError)):
        return ObjectStorageUnavailableError(f"Object storage unavailable or timed out during {operation}.")
    return ObjectStorageError(f"Unexpected object storage failure during {operation}.")


class SupabaseS3StorageAdapter:
    """Private S3-compatible object storage adapter for Supabase Storage."""

    provider_name = "supabase_s3"

    def __init__(
        self,
        *,
        endpoint_url: str,
        region_name: str,
        bucket: str,
        access_key_id: str,
        secret_access_key: str,
        connect_timeout: int = 10,
        read_timeout: int = 30,
        default_signed_url_expire_seconds: int = 300,
        client=None,
    ) -> None:
        self.endpoint_url = endpoint_url.strip().rstrip("/")
        self.region_name = region_name.strip()
        self.bucket = bucket.strip()
        self.default_signed_url_expire_seconds = default_signed_url_expire_seconds
        self._client = client or boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            region_name=self.region_name,
            aws_access_key_id=access_key_id.strip(),
            aws_secret_access_key=secret_access_key.strip(),
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=connect_timeout,
                read_timeout=read_timeout,
                retries={"max_attempts": 2, "mode": "standard"},
            ),
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "SupabaseS3StorageAdapter":
        if not settings.uses_supabase_s3:
            raise ObjectStorageError("Supabase S3 storage backend is not enabled.")
        return cls(
            endpoint_url=settings.supabase_s3_endpoint,
            region_name=settings.supabase_s3_region,
            bucket=settings.supabase_s3_bucket,
            access_key_id=settings.supabase_s3_access_key_id,
            secret_access_key=settings.supabase_s3_secret_access_key,
            connect_timeout=settings.supabase_s3_connect_timeout_seconds,
            read_timeout=settings.supabase_s3_read_timeout_seconds,
            default_signed_url_expire_seconds=settings.supabase_s3_signed_url_expire_seconds,
        )

    def upload_file_from_path(
        self,
        object_key: str,
        source_path: Path,
        *,
        content_type: str = "application/pdf",
        metadata: dict[str, str] | None = None,
    ) -> dict:
        key = validate_object_key(object_key)
        if not source_path.is_file():
            raise ObjectStorageError("Source file for object upload does not exist.")
        expected_size = source_path.stat().st_size
        sha256_hex = compute_file_sha256(source_path)
        extra_args: dict = {"ContentType": content_type}
        if metadata:
            extra_args["Metadata"] = {str(k): str(v) for k, v in metadata.items()}
        try:
            self._client.upload_file(
                str(source_path),
                self.bucket,
                key,
                ExtraArgs=extra_args,
            )
            head = self._client.head_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise _translate_s3_error(exc, "upload", key) from exc

        remote_size = int(head.get("ContentLength", -1))
        if remote_size != expected_size:
            try:
                self._client.delete_object(Bucket=self.bucket, Key=key)
            except Exception:
                pass
            raise ObjectStorageError("Uploaded object size verification failed.")

        return {
            "provider": self.provider_name,
            "bucket": self.bucket,
            "object_key": key,
            "content_type": head.get("ContentType") or content_type,
            "size_bytes": remote_size,
            "sha256": sha256_hex,
            "etag": str(head.get("ETag", "")).strip('"') or None,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }

    def upload_bytes(
        self,
        object_key: str,
        data: bytes,
        *,
        content_type: str = "application/pdf",
    ) -> dict:
        key = validate_object_key(object_key)
        sha256_hex = hashlib.sha256(data).hexdigest()
        try:
            self._client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
            head = self._client.head_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise _translate_s3_error(exc, "upload_bytes", key) from exc

        remote_size = int(head.get("ContentLength", -1))
        if remote_size != len(data):
            raise ObjectStorageError("Uploaded byte size verification failed.")
        return {
            "provider": self.provider_name,
            "bucket": self.bucket,
            "object_key": key,
            "content_type": head.get("ContentType") or content_type,
            "size_bytes": remote_size,
            "sha256": sha256_hex,
            "etag": str(head.get("ETag", "")).strip('"') or None,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }

    def download_bytes(self, object_key: str) -> bytes:
        key = validate_object_key(object_key)
        try:
            resp = self._client.get_object(Bucket=self.bucket, Key=key)
            body = resp["Body"]
            try:
                return body.read()
            finally:
                body.close()
        except Exception as exc:
            raise _translate_s3_error(exc, "download", key) from exc

    def stream_object(self, object_key: str, chunk_size: int = 65536) -> Iterator[bytes]:
        key = validate_object_key(object_key)
        try:
            resp = self._client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise _translate_s3_error(exc, "stream", key) from exc

        body = resp["Body"]

        def _iter() -> Iterator[bytes]:
            try:
                while True:
                    chunk = body.read(chunk_size)
                    if not chunk:
                        break
                    yield chunk
            finally:
                body.close()

        return _iter()

    def object_exists(self, object_key: str) -> bool:
        key = validate_object_key(object_key)
        try:
            self._client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            if _is_not_found_client_error(exc):
                return False
            raise _translate_s3_error(exc, "head", key) from exc
        except Exception as exc:
            raise _translate_s3_error(exc, "head", key) from exc

    def get_object_metadata(self, object_key: str) -> dict:
        key = validate_object_key(object_key)
        try:
            head = self._client.head_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise _translate_s3_error(exc, "metadata", key) from exc
        return {
            "provider": self.provider_name,
            "bucket": self.bucket,
            "object_key": key,
            "content_length": int(head.get("ContentLength", 0)),
            "content_type": head.get("ContentType"),
            "etag": str(head.get("ETag", "")).strip('"') or None,
            "last_modified": head.get("LastModified"),
        }

    def delete_object(self, object_key: str) -> bool:
        key = validate_object_key(object_key)
        try:
            self._client.delete_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            if _is_not_found_client_error(exc):
                return True
            raise _translate_s3_error(exc, "delete", key) from exc
        except Exception as exc:
            raise _translate_s3_error(exc, "delete", key) from exc

    def generate_signed_download_url(
        self,
        object_key: str,
        *,
        expires_in: int | None = None,
        download_filename: str | None = None,
    ) -> str:
        key = validate_object_key(object_key)
        ttl = expires_in if expires_in is not None else self.default_signed_url_expire_seconds
        params: dict = {"Bucket": self.bucket, "Key": key}
        if download_filename:
            safe_disp = re.sub(r'[^A-Za-z0-9._ -]+', "_", download_filename).strip() or "document.pdf"
            params["ResponseContentDisposition"] = f'attachment; filename="{safe_disp}"'
        try:
            return self._client.generate_presigned_url(
                "get_object",
                Params=params,
                ExpiresIn=ttl,
            )
        except Exception as exc:
            raise _translate_s3_error(exc, "presign", key) from exc

    def check_connectivity(self) -> tuple[bool, str | None]:
        try:
            self._client.head_bucket(Bucket=self.bucket)
            return True, None
        except Exception as exc:
            translated = _translate_s3_error(exc, "health_check")
            return False, str(translated)


def get_object_storage_adapter(settings: Settings) -> SupabaseS3StorageAdapter | None:
    """Return configured Supabase S3 adapter or None when using local filesystem storage."""
    if not settings.uses_supabase_s3:
        return None
    return SupabaseS3StorageAdapter.from_settings(settings)
