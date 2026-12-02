"""
Purpose: Sandbox lifecycle management: create, open, reset, delete, and expire sandboxes.
Input: seed_path (Path), sandboxes_dir (Path), config (DbConfig).
Output: Typed CRUD via SandboxRepository, and sandbox lifecycle operations.
Called by: backend.app.demo (startup, per-visitor), backend.app.db (via __init__).
Calls: backend.app.db.schema, backend.app.db.session_id, backend.app.db.repository,
    backend.app.contracts.errors (AppError), backend.app.contracts.vocab (ErrorCode),
    backend.app.config (DbConfig), backend.app.clock (require_aware_now), sqlite3, pathlib, threading, os.
If it breaks check: docs/build_guide.md section C4; ensure no path traversal and atomic file ops.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

from backend.app.clock import require_aware_now
from backend.app.config import DbConfig
from backend.app.contracts.errors import AppError
from backend.app.contracts.vocab import ErrorCode

from .repository import SandboxRepository
from .schema import (
    SCHEMA_VERSION,
    configure_connection,
    decode_instant,
    encode_instant,
    storage_error,
)
from .session_id import SESSION_ID_PATTERN, validate_session_id

COMPONENT: Final[str] = "C4"
_SANDBOX_SUFFIX: Final[str] = ".db"


def _app_error(step: str, code: ErrorCode, message: str) -> AppError:
    return AppError(
        component=COMPONENT,
        step=step,
        code=code,
        message_dev=f"{step}: {message}",
        retryable=False,
    )


class SandboxManager:
    """Manages the sandbox lifecycle: create, open, reset, delete, cleanup_expired."""

    def __init__(
        self,
        *,
        seed_path: Path,
        sandboxes_dir: Path,
        config: DbConfig,
    ) -> None:
        """Initialize the manager. No default paths; fail loudly if invalid.

        IN: seed_path (Path), sandboxes_dir (Path), config (DbConfig).
        OUT: None. FAILS-WITH: AppError(component=C4, step=init_manager, code=VALIDATION_ERROR)
            if any argument is wrong type. FAILS-WITH: AppError(component=C4, step=init_manager,
            code=CONFIG_MISSING) if seed_path is not an existing file or sandboxes_dir is not
            an existing directory. The constructor creates no file or directory.
        """
        step = "init_manager"
        if not isinstance(seed_path, Path):
            raise _app_error(step, ErrorCode.VALIDATION_ERROR, "seed_path must be a Path")
        if not isinstance(sandboxes_dir, Path):
            raise _app_error(step, ErrorCode.VALIDATION_ERROR, "sandboxes_dir must be a Path")
        if not isinstance(config, DbConfig):
            raise _app_error(step, ErrorCode.VALIDATION_ERROR, "config must be a DbConfig")
        if not seed_path.is_file():
            raise _app_error(step, ErrorCode.CONFIG_MISSING, "seed file not found")
        if not sandboxes_dir.is_dir():
            raise _app_error(step, ErrorCode.CONFIG_MISSING, "sandboxes directory not found")

        self._seed_path = seed_path.resolve()
        self._sandboxes_dir = sandboxes_dir.resolve()
        self._config = config
        self._session_locks: dict[str, threading.Lock] = {}
        self._session_locks_lock = threading.Lock()

    def _sandbox_path(self, session_id: str, step: str) -> Path:
        sid = validate_session_id(session_id, step=step)
        path = self._sandboxes_dir / f"{sid}{_SANDBOX_SUFFIX}"
        if path.parent != self._sandboxes_dir:
            raise _app_error(step, ErrorCode.VALIDATION_ERROR, "session_id resulted in an invalid path")
        return path

    def _get_session_lock(self, session_id: str) -> threading.Lock:
        with self._session_locks_lock:
            return self._session_locks.setdefault(session_id, threading.Lock())

    def _temp_path(self, session_id: str) -> Path:
        return self._sandboxes_dir / f"{session_id}.{os.urandom(4).hex()}.tmp"

    def _build_from_seed(self, step: str, tmp: Path, now: datetime) -> None:
        """Copy the seed into tmp and stamp both meta rows. Every connection is closed before returning."""
        if not self._seed_path.is_file():
            raise _app_error(step, ErrorCode.CONFIG_MISSING, "seed file not found")
        stamp = encode_instant(now)
        try:
            src = sqlite3.connect(f"{self._seed_path.as_uri()}?mode=ro", uri=True)
            try:
                if src.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                    raise _app_error(step, ErrorCode.VALIDATION_ERROR, "seed schema version mismatch")
                dst = sqlite3.connect(tmp)
                try:
                    src.backup(dst)
                    dst.executemany(
                        "INSERT INTO sandbox_meta (key, value) VALUES (?, ?)",
                        [("created_at", stamp), ("last_seen", stamp)],
                    )
                    dst.commit()
                finally:
                    dst.close()
            finally:
                src.close()
        except (sqlite3.Error, OSError) as exc:
            raise storage_error(step, exc) from exc

    def _read_last_seen(self, path: Path) -> datetime:
        step = "cleanup_expired"
        try:
            conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
            try:
                rows = conn.execute("SELECT value FROM sandbox_meta WHERE key = 'last_seen'").fetchall()
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            raise storage_error(step, exc) from exc
        if len(rows) != 1:
            raise _app_error(step, ErrorCode.VALIDATION_ERROR, "last_seen is missing")
        try:
            return decode_instant(rows[0][0])
        except (ValueError, TypeError) as exc:
            raise _app_error(step, ErrorCode.VALIDATION_ERROR, "last_seen is invalid") from exc

    def create(self, session_id: str, now: datetime) -> None:
        """Create a sandbox from the seed. Fails if the sandbox already exists.

        IN: session_id (str), now (aware datetime).
        OUT: None. FAILS-WITH: AppError with step create_sandbox on a bad id, a seed version mismatch,
            a missing seed (CONFIG_MISSING), a storage failure, or if the sandbox file already exists;
            AppError with step validate_now if now is naive. No temp file remains after a failure.
        """
        step = "create_sandbox"
        sid = validate_session_id(session_id, step=step)
        require_aware_now(now, component=COMPONENT, step="validate_now")
        final = self._sandbox_path(sid, step)

        with self._get_session_lock(sid):
            tmp = self._temp_path(sid)
            try:
                self._build_from_seed(step, tmp, now)
                try:
                    os.link(tmp, final)
                except FileExistsError as exc:
                    raise _app_error(step, ErrorCode.VALIDATION_ERROR, "sandbox already exists") from exc
                except OSError as exc:
                    raise storage_error(step, exc) from exc
            finally:
                tmp.unlink(missing_ok=True)

    def exists(self, session_id: str) -> bool:
        """Return True if the sandbox file exists.

        IN: session_id (str).
        OUT: bool. FAILS-WITH: AppError(component=C4, step=exists_sandbox, code=VALIDATION_ERROR)
            if session_id is invalid. Does not read or reveal anything about contributions.
        """
        return self._sandbox_path(session_id, "exists_sandbox").is_file()

    @contextmanager
    def open(self, session_id: str, now: datetime) -> Iterator[SandboxRepository]:
        """Open a sandbox and yield a repository. Sets last_seen and holds the session lock.

        IN: session_id (str), now (aware datetime).
        OUT: SandboxRepository bound to the sandbox. FAILS-WITH: AppError(component=C4,
            step=open_sandbox, code=SANDBOX_NOT_FOUND, retryable=False) if the sandbox does not exist,
            or AppError(step=open_sandbox) if the database cannot be opened.
            On normal exit the transaction commits. On an exception the transaction rolls back and the
            exception is re-raised unchanged. In both cases the connection closes and the lock releases,
            and the repository raises on any later call.

        Lifetime: while in the with-block, reset, delete, and cleanup_expired for this session_id
            wait rather than replace or remove the file.
        """
        step = "open_sandbox"
        sid = validate_session_id(session_id, step=step)
        require_aware_now(now, component=COMPONENT, step="validate_now")
        final = self._sandbox_path(sid, step)

        with self._get_session_lock(sid):
            if not final.is_file():
                raise _app_error(step, ErrorCode.SANDBOX_NOT_FOUND, "sandbox not found")
            try:
                conn = sqlite3.connect(final)
            except (sqlite3.Error, OSError) as exc:
                raise storage_error(step, exc) from exc
            try:
                configure_connection(conn)
                conn.execute(
                    "INSERT OR REPLACE INTO sandbox_meta (key, value) VALUES (?, ?)",
                    ("last_seen", encode_instant(now)),
                )
                conn.commit()
            except (sqlite3.Error, OSError) as exc:
                conn.close()
                raise storage_error(step, exc) from exc
            with SandboxRepository(conn) as repo:
                yield repo

    def reset(self, session_id: str, now: datetime) -> None:
        """Reset a sandbox to the exact seed state.

        IN: session_id (str), now (aware datetime).
        OUT: None. FAILS-WITH: AppError(component=C4, step=reset_sandbox, code=SANDBOX_NOT_FOUND)
            if the sandbox does not exist; code=CONFIG_MISSING if the seed file is gone;
            retryable=True if the OS refuses to replace the file (for example it is held open elsewhere).
            Atomic: a reader sees the old file or the new file, never a mixture. On failure the old
            file is unchanged and no temp file remains.
        """
        step = "reset_sandbox"
        sid = validate_session_id(session_id, step=step)
        require_aware_now(now, component=COMPONENT, step="validate_now")
        final = self._sandbox_path(sid, step)

        with self._get_session_lock(sid):
            if not final.is_file():
                raise _app_error(step, ErrorCode.SANDBOX_NOT_FOUND, "sandbox not found")
            tmp = self._temp_path(sid)
            try:
                self._build_from_seed(step, tmp, now)
                try:
                    os.replace(tmp, final)
                except OSError as exc:
                    raise storage_error(step, exc) from exc
            finally:
                tmp.unlink(missing_ok=True)

    def delete(self, session_id: str) -> None:
        """Delete a sandbox.

        IN: session_id (str).
        OUT: None. FAILS-WITH: AppError(component=C4, step=delete_sandbox, code=SANDBOX_NOT_FOUND)
            if the sandbox does not exist; AppError(step=delete_sandbox) if the OS refuses the delete.
        """
        step = "delete_sandbox"
        sid = validate_session_id(session_id, step=step)
        final = self._sandbox_path(sid, step)

        with self._get_session_lock(sid):
            if not final.is_file():
                raise _app_error(step, ErrorCode.SANDBOX_NOT_FOUND, "sandbox not found")
            try:
                final.unlink()
            except OSError as exc:
                raise storage_error(step, exc) from exc

    def cleanup_expired(self, now: datetime) -> list[str]:
        """Delete every sandbox whose last_seen is older than the TTL (strict comparison of instants).

        IN: now (aware datetime).
        OUT: sorted list of deleted session_ids. FAILS-WITH: AppError(component=C4,
            step=cleanup_expired) if the directory cannot be listed, a delete is refused, or any
            candidate sandbox cannot be read as a database (reported after all others are processed;
            such a file is left in place). last_seen is re-read under the session lock before deletion,
            so a sandbox touched by open just before the decision is kept.
        """
        step = "cleanup_expired"
        require_aware_now(now, component=COMPONENT, step="validate_now")
        ttl = timedelta(hours=self._config.sandbox_ttl_hours)

        try:
            names = sorted(os.listdir(self._sandboxes_dir))
        except OSError as exc:
            raise storage_error(step, exc) from exc
        candidates = [
            name[: -len(_SANDBOX_SUFFIX)]
            for name in names
            if name.endswith(_SANDBOX_SUFFIX) and SESSION_ID_PATTERN.fullmatch(name[: -len(_SANDBOX_SUFFIX)])
        ]

        deleted: list[str] = []
        unreadable: list[str] = []
        for sid in candidates:
            final = self._sandboxes_dir / f"{sid}{_SANDBOX_SUFFIX}"
            with self._get_session_lock(sid):
                if not final.is_file():
                    continue
                try:
                    last_seen = self._read_last_seen(final)
                except AppError:
                    unreadable.append(sid)
                    continue
                if now - last_seen > ttl:
                    try:
                        final.unlink()
                    except OSError as exc:
                        raise storage_error(step, exc) from exc
                    deleted.append(sid)

        if unreadable:
            raise _app_error(
                step, ErrorCode.VALIDATION_ERROR, f"unreadable sandboxes: {', '.join(unreadable)}"
            )
        return sorted(deleted)
