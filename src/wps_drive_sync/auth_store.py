"""SQLite-backed storage for user auth sessions and drive grants."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3


@dataclass(slots=True)
class UserSession:
    access_token: str
    refresh_token: str
    expires_at: int
    token_type: str


@dataclass(slots=True)
class DriveGrant:
    drive_id: str
    subject_id: str
    role_id: str
    granted_at: int


class AuthStore:
    """Persist user auth state and drive grants in SQLite."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        if self._db_path.parent != Path("."):
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def save_user_session(self, session: UserSession) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("DELETE FROM user_auth_session")
            conn.execute(
                """
                INSERT INTO user_auth_session (
                    singleton_key, access_token, refresh_token, expires_at, token_type
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    "current",
                    session.access_token,
                    session.refresh_token,
                    session.expires_at,
                    session.token_type,
                ),
            )

    def load_user_session(self) -> UserSession | None:
        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute(
                """
                SELECT access_token, refresh_token, expires_at, token_type
                FROM user_auth_session
                WHERE singleton_key = ?
                """,
                ("current",),
            ).fetchone()
        if row is None:
            return None
        return UserSession(
            access_token=str(row[0]),
            refresh_token=str(row[1]),
            expires_at=int(row[2]),
            token_type=str(row[3]),
        )

    def delete_user_session(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("DELETE FROM user_auth_session")

    def save_drive_grant(self, grant: DriveGrant) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO drive_grants (drive_id, subject_id, role_id, granted_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(drive_id) DO UPDATE SET
                    subject_id=excluded.subject_id,
                    role_id=excluded.role_id,
                    granted_at=excluded.granted_at
                """,
                (
                    grant.drive_id,
                    grant.subject_id,
                    grant.role_id,
                    grant.granted_at,
                ),
            )

    def load_drive_grant(self, drive_id: str) -> DriveGrant | None:
        with sqlite3.connect(self._db_path) as conn:
            row = conn.execute(
                """
                SELECT drive_id, subject_id, role_id, granted_at
                FROM drive_grants
                WHERE drive_id = ?
                """,
                (drive_id,),
            ).fetchone()
        if row is None:
            return None
        return DriveGrant(
            drive_id=str(row[0]),
            subject_id=str(row[1]),
            role_id=str(row[2]),
            granted_at=int(row[3]),
        )

    def list_drive_grants(self) -> dict[str, DriveGrant]:
        with sqlite3.connect(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT drive_id, subject_id, role_id, granted_at
                FROM drive_grants
                ORDER BY drive_id
                """
            ).fetchall()
        grants = [
            DriveGrant(
                drive_id=str(row[0]),
                subject_id=str(row[1]),
                role_id=str(row[2]),
                granted_at=int(row[3]),
            )
            for row in rows
        ]
        return {grant.drive_id: grant for grant in grants}

    def _initialize(self) -> None:
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_auth_session (
                    singleton_key TEXT PRIMARY KEY,
                    access_token TEXT NOT NULL,
                    refresh_token TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    token_type TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS drive_grants (
                    drive_id TEXT PRIMARY KEY,
                    subject_id TEXT NOT NULL,
                    role_id TEXT NOT NULL,
                    granted_at INTEGER NOT NULL
                )
                """
            )
