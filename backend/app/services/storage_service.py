"""Private file storage service with path-traversal and overwrite protection."""

import os
from pathlib import Path
import shutil
import tempfile


class StorageError(RuntimeError):
    """Raised when private file storage operations fail."""


def generate_storage_filename(document_id: str) -> str:
    """Generate a UUID-based internal PDF filename."""
    return f"{document_id}.pdf"


def resolve_safe_storage_path(storage_dir: Path, storage_filename: str) -> Path:
    """Resolve a storage path and verify it stays strictly inside storage_dir."""
    if (
        not storage_filename
        or "/" in storage_filename
        or "\\" in storage_filename
        or ".." in storage_filename
    ):
        raise StorageError("Invalid internal storage filename.")

    base_dir = storage_dir.resolve()
    target_path = (base_dir / storage_filename).resolve()
    if target_path.parent != base_dir:
        raise StorageError("Resolved storage path escapes configured storage directory.")
    return target_path


def save_upload_bytes(
    storage_dir: Path,
    storage_filename: str,
    file_bytes: bytes,
) -> Path:
    """Persist uploaded PDF bytes atomically to private storage without overwriting."""
    storage_dir.mkdir(parents=True, exist_ok=True)
    target_path = resolve_safe_storage_path(storage_dir, storage_filename)
    if target_path.exists():
        raise StorageError("Target storage file already exists.")

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".tmp",
            prefix="dpr_store_",
            dir=storage_dir,
            delete=False,
        ) as tmp:
            tmp.write(file_bytes)
            temp_path = Path(tmp.name)

        os.replace(temp_path, target_path)
        return target_path
    except OSError as exc:
        if temp_path is not None and temp_path.exists():
            try:
                os.unlink(temp_path)
            except OSError:
                pass
        raise StorageError("Failed to store uploaded document safely.") from exc


def save_upload_from_path(
    storage_dir: Path,
    storage_filename: str,
    source_path: Path,
) -> Path:
    """Persist an already-validated PDF file atomically into private storage."""
    storage_dir.mkdir(parents=True, exist_ok=True)
    target_path = resolve_safe_storage_path(storage_dir, storage_filename)
    if target_path.exists():
        raise StorageError("Target storage file already exists.")

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".tmp",
            prefix="dpr_store_",
            dir=storage_dir,
            delete=False,
        ) as tmp:
            temp_path = Path(tmp.name)
            with source_path.open("rb") as src:
                shutil.copyfileobj(src, tmp, length=64 * 1024)

        os.replace(temp_path, target_path)
        return target_path
    except OSError as exc:
        if temp_path is not None and temp_path.exists():
            try:
                os.unlink(temp_path)
            except OSError:
                pass
        raise StorageError("Failed to store uploaded document safely.") from exc


def delete_stored_file(
    storage_dir: Path,
    storage_filename: str,
) -> tuple[bool, str | None]:
    """Safely delete a stored file strictly inside storage_dir."""
    try:
        target_path = resolve_safe_storage_path(storage_dir, storage_filename)
    except StorageError as exc:
        return False, str(exc)

    if not target_path.exists():
        return True, None

    try:
        os.unlink(target_path)
        return True, None
    except OSError:
        return False, "Failed to delete stored PDF file from disk."
