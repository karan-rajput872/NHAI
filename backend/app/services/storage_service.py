"""Private file storage service with path-traversal, containment, and quarantine support."""

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import tempfile
import threading
import uuid


_ACTIVE_STORAGE_LOCK = threading.Lock()
_ACTIVE_STORAGE_FILES: dict[str, int] = {}


@contextmanager
def track_active_storage_file(storage_filename: str) -> Iterator[None]:
    """Track an actively processed storage filename so cleanup skips in-flight files."""
    with _ACTIVE_STORAGE_LOCK:
        _ACTIVE_STORAGE_FILES[storage_filename] = (
            _ACTIVE_STORAGE_FILES.get(storage_filename, 0) + 1
        )
    try:
        yield
    finally:
        with _ACTIVE_STORAGE_LOCK:
            count = _ACTIVE_STORAGE_FILES.get(storage_filename, 0)
            if count <= 1:
                _ACTIVE_STORAGE_FILES.pop(storage_filename, None)
            else:
                _ACTIVE_STORAGE_FILES[storage_filename] = count - 1


def get_active_storage_files() -> set[str]:
    """Return a snapshot of storage filenames currently marked as in-flight."""
    with _ACTIVE_STORAGE_LOCK:
        return set(_ACTIVE_STORAGE_FILES.keys())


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


def _ensure_no_symlink_or_dir(base_dir: Path, filename: str, resolved_path: Path) -> None:
    """Reject symlinks and directories before destructive file operations."""
    raw_candidate = base_dir.resolve() / filename
    if raw_candidate.is_symlink() or resolved_path.is_symlink():
        raise StorageError("Refusing to operate on symbolic link in storage.")
    if resolved_path.is_dir():
        raise StorageError("Refusing to delete or move a directory in storage.")


def _move_file_safely(src: Path, dst: Path) -> None:
    """Move a file atomically when possible, falling back across filesystems."""
    try:
        os.replace(src, dst)
    except OSError:
        shutil.move(str(src), str(dst))


def delete_stored_file(
    storage_dir: Path,
    storage_filename: str,
) -> tuple[bool, str | None]:
    """Safely delete a stored file strictly inside storage_dir."""
    if not storage_filename or storage_filename.startswith(".") or storage_filename.endswith(".tmp"):
        return False, "Refusing to delete protected or temporary storage entry."

    try:
        target_path = resolve_safe_storage_path(storage_dir, storage_filename)
        _ensure_no_symlink_or_dir(storage_dir, storage_filename, target_path)
    except StorageError as exc:
        return False, str(exc)

    if not target_path.exists():
        return True, None

    try:
        os.unlink(target_path)
        return True, None
    except OSError:
        return False, "Failed to delete stored PDF file from disk."


def move_to_quarantine(
    storage_dir: Path,
    quarantine_dir: Path,
    storage_filename: str,
    quarantine_filename: str | None = None,
) -> tuple[str, int, float]:
    """Move a stored file into quarantine_dir without overwriting existing items."""
    src_path = resolve_safe_storage_path(storage_dir, storage_filename)
    _ensure_no_symlink_or_dir(storage_dir, storage_filename, src_path)
    if not src_path.exists():
        raise StorageError(f"Stored file '{storage_filename}' does not exist.")

    quarantine_dir.mkdir(parents=True, exist_ok=True)
    q_name = quarantine_filename or f"{uuid.uuid4().hex}_{storage_filename}"
    dst_path = resolve_safe_storage_path(quarantine_dir, q_name)
    if dst_path.exists():
        raise StorageError(f"Quarantine target '{q_name}' already exists.")

    stat_result = src_path.stat()
    try:
        _move_file_safely(src_path, dst_path)
    except OSError as exc:
        raise StorageError(f"Failed to move '{storage_filename}' to quarantine.") from exc

    return q_name, int(stat_result.st_size), float(stat_result.st_mtime)


def restore_from_quarantine(
    quarantine_dir: Path,
    storage_dir: Path,
    quarantine_filename: str,
    target_filename: str,
) -> Path:
    """Restore a quarantined file back to storage_dir without overwriting existing files."""
    src_path = resolve_safe_storage_path(quarantine_dir, quarantine_filename)
    _ensure_no_symlink_or_dir(quarantine_dir, quarantine_filename, src_path)
    if not src_path.exists():
        raise StorageError(f"Quarantined file '{quarantine_filename}' does not exist.")

    storage_dir.mkdir(parents=True, exist_ok=True)
    dst_path = resolve_safe_storage_path(storage_dir, target_filename)
    if dst_path.exists():
        raise StorageError(
            f"Cannot restore '{target_filename}': destination file already exists."
        )

    try:
        _move_file_safely(src_path, dst_path)
    except OSError as exc:
        raise StorageError(f"Failed to restore '{quarantine_filename}' from quarantine.") from exc

    return dst_path


def purge_quarantined_file(
    quarantine_dir: Path,
    quarantine_filename: str,
) -> tuple[bool, str | None]:
    """Permanently delete a file strictly inside quarantine_dir."""
    try:
        target_path = resolve_safe_storage_path(quarantine_dir, quarantine_filename)
        _ensure_no_symlink_or_dir(quarantine_dir, quarantine_filename, target_path)
    except StorageError as exc:
        return False, str(exc)

    if not target_path.exists():
        return True, None

    try:
        os.unlink(target_path)
        return True, None
    except OSError:
        return False, "Failed to purge quarantined file from disk."
