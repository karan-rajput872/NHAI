"""Durable pre-operation storage journal and cross-process lock markers (Phase K)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
from typing import Iterator
import uuid


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _journal_dir(quarantine_dir: Path) -> Path:
    path = Path(quarantine_dir).resolve() / ".journal"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _locks_dir(storage_dir: Path) -> Path:
    path = Path(storage_dir).resolve() / ".locks"
    path.mkdir(parents=True, exist_ok=True)
    return path


def record_quarantine_intent(
    quarantine_dir: Path,
    *,
    operation_id: str | None = None,
    document_id: str | None,
    storage_filename: str,
    source_path: Path,
    quarantine_path: Path,
) -> Path:
    """Persist durable pre-operation intent before moving a file to quarantine."""
    op_id = operation_id or str(uuid.uuid4())
    j_dir = _journal_dir(quarantine_dir)
    entry_path = j_dir / f"{op_id}.json"
    payload = {
        "operation_id": op_id,
        "state": "INTENT_QUARANTINE",
        "document_id": document_id,
        "storage_filename": storage_filename,
        "source_path": str(source_path),
        "quarantine_path": str(quarantine_path),
        "created_at": _utc_now().isoformat(),
        "updated_at": _utc_now().isoformat(),
    }
    tmp_path = j_dir / f".{op_id}.tmp"
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, entry_path)
    return entry_path


def complete_quarantine_journal(entry_path: Path, *, state: str = "COMMITTED") -> None:
    """Update journal entry state after DB commit or rollback."""
    if not entry_path.exists():
        return
    try:
        payload = json.loads(entry_path.read_text(encoding="utf-8"))
        payload["state"] = state
        payload["updated_at"] = _utc_now().isoformat()
        tmp_path = entry_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp_path, entry_path)
    except OSError:
        pass


def recover_pending_journal_entries(
    quarantine_dir: Path,
    *,
    active_db_filenames: set[str],
) -> list[dict]:
    """Idempotently recover interrupted INTENT_QUARANTINE entries on restart.

    - If the filename still has a valid DB reference and is in quarantine (not source),
      restore it safely to source_path.
    - Never overwrites an existing source_path and never deletes valid DB-referenced files.
    """
    j_dir = _journal_dir(quarantine_dir)
    results: list[dict] = []
    for entry_path in sorted(j_dir.glob("*.json")):
        try:
            payload = json.loads(entry_path.read_text(encoding="utf-8"))
        except Exception:
            continue

        if payload.get("state") != "INTENT_QUARANTINE":
            continue

        filename = str(payload.get("storage_filename") or "")
        raw_src = str(payload.get("source_path") or "")
        raw_q = str(payload.get("quarantine_path") or "")
        if not filename or not raw_src:
            complete_quarantine_journal(entry_path, state="INCOMPLETE_IGNORED")
            results.append(
                {
                    "operation_id": payload.get("operation_id"),
                    "storage_filename": filename,
                    "action": "INCOMPLETE_IGNORED",
                }
            )
            continue

        src = Path(raw_src)
        q_path = Path(raw_q)
        action = "NOOP"

        if filename in active_db_filenames:
            if not src.exists() and q_path.exists():
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(q_path), str(src))
                action = "RESTORED_FROM_QUARANTINE"
            else:
                action = "ALREADY_PRESENT"
            complete_quarantine_journal(entry_path, state="RECOVERED")
        else:
            complete_quarantine_journal(entry_path, state="ORPHAN_CONFIRMED")
            action = "MARKED_ORPHAN_CONFIRMED"

        results.append(
            {
                "operation_id": payload.get("operation_id"),
                "storage_filename": filename,
                "action": action,
            }
        )
    return results


@contextmanager
def acquire_cross_process_storage_lock(
    storage_dir: Path,
    storage_filename: str,
    *,
    ttl_seconds: int = 300,
) -> Iterator[None]:
    """Durable file-based lock marker with PID and expiry for multi-worker coordination."""
    locks = _locks_dir(storage_dir)
    safe_name = storage_filename.replace("/", "_").replace("\\", "_")
    lock_file = locks / f"{safe_name}.lock"
    now = _utc_now()
    payload = {
        "storage_filename": storage_filename,
        "pid": os.getpid(),
        "acquired_at": now.isoformat(),
        "expires_at": (now + timedelta(seconds=ttl_seconds)).isoformat(),
    }
    lock_file.write_text(json.dumps(payload), encoding="utf-8")
    try:
        yield
    finally:
        lock_file.unlink(missing_ok=True)


def list_cross_process_active_files(storage_dir: Path) -> set[str]:
    """Return non-expired locked storage filenames from durable lock markers."""
    locks = _locks_dir(storage_dir)
    now = _utc_now()
    active: set[str] = set()
    for lock_file in locks.glob("*.lock"):
        try:
            payload = json.loads(lock_file.read_text(encoding="utf-8"))
            expires_at = datetime.fromisoformat(str(payload.get("expires_at")))
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at >= now and payload.get("storage_filename"):
                active.add(str(payload["storage_filename"]))
            else:
                lock_file.unlink(missing_ok=True)
        except Exception:
            continue
    return active
