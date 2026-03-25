"""SQLite-backed sync state storage."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3


@dataclass(slots=True)
class SyncStateRecord:
    local_path: str
    drive_id: str
    file_id: str
    parent_id: str
    remote_name: str
    local_size: int
    local_mtime_ns: int
    local_sha256: str
    remote_version: int
    remote_mtime: int
    last_sync_at: int
    status: str


class StateStore:
    """Persist local/remote mappings in SQLite."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        if self._db_path.parent != Path("."):
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def upsert(self, record: SyncStateRecord) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO sync_state (
                    local_path, drive_id, file_id, parent_id, remote_name,
                    local_size, local_mtime_ns, local_sha256,
                    remote_version, remote_mtime, last_sync_at, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(local_path) DO UPDATE SET
                    drive_id=excluded.drive_id,
                    file_id=excluded.file_id,
                    parent_id=excluded.parent_id,
                    remote_name=excluded.remote_name,
                    local_size=excluded.local_size,
                    local_mtime_ns=excluded.local_mtime_ns,
                    local_sha256=excluded.local_sha256,
                    remote_version=excluded.remote_version,
                    remote_mtime=excluded.remote_mtime,
                    last_sync_at=excluded.last_sync_at,
                    status=excluded.status
                """,
                (
                    record.local_path,
                    record.drive_id,
                    record.file_id,
                    record.parent_id,
                    record.remote_name,
                    record.local_size,
                    record.local_mtime_ns,
                    record.local_sha256,
                    record.remote_version,
                    record.remote_mtime,
                    record.last_sync_at,
                    record.status,
                ),
            )

    def get(self, local_path: str) -> SyncStateRecord | None:
        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute(
                """
                SELECT
                    local_path, drive_id, file_id, parent_id, remote_name,
                    local_size, local_mtime_ns, local_sha256,
                    remote_version, remote_mtime, last_sync_at, status
                FROM sync_state
                WHERE local_path = ?
                """,
                (local_path,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def list_all(self) -> dict[str, SyncStateRecord]:
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    local_path, drive_id, file_id, parent_id, remote_name,
                    local_size, local_mtime_ns, local_sha256,
                    remote_version, remote_mtime, last_sync_at, status
                FROM sync_state
                """
            ).fetchall()
        return {
            record.local_path: record
            for record in (self._row_to_record(row) for row in rows)
        }

    def _initialize(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sync_state (
                    local_path TEXT PRIMARY KEY,
                    drive_id TEXT NOT NULL,
                    file_id TEXT NOT NULL,
                    parent_id TEXT NOT NULL,
                    remote_name TEXT NOT NULL,
                    local_size INTEGER NOT NULL,
                    local_mtime_ns INTEGER NOT NULL,
                    local_sha256 TEXT NOT NULL,
                    remote_version INTEGER NOT NULL,
                    remote_mtime INTEGER NOT NULL,
                    last_sync_at INTEGER NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _row_to_record(row: tuple[object, ...]) -> SyncStateRecord:
        return SyncStateRecord(
            local_path=str(row[0]),
            drive_id=str(row[1]),
            file_id=str(row[2]),
            parent_id=str(row[3]),
            remote_name=str(row[4]),
            local_size=int(row[5]),
            local_mtime_ns=int(row[6]),
            local_sha256=str(row[7]),
            remote_version=int(row[8]),
            remote_mtime=int(row[9]),
            last_sync_at=int(row[10]),
            status=str(row[11]),
        )
