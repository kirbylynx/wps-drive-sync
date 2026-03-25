from pathlib import Path

from wps_drive_sync.auth_store import AuthStore, DriveGrant, UserSession


def test_auth_store_round_trips_user_session(tmp_path: Path) -> None:
    db_path = tmp_path / "sync.db"
    store = AuthStore(db_path)
    session = UserSession(
        access_token="user-access-1",
        refresh_token="user-refresh-1",
        expires_at=1234567890,
        token_type="bearer",
    )

    store.save_user_session(session)

    assert store.load_user_session() == session


def test_auth_store_overwrites_existing_user_session(tmp_path: Path) -> None:
    db_path = tmp_path / "sync.db"
    store = AuthStore(db_path)

    store.save_user_session(
        UserSession(
            access_token="user-access-1",
            refresh_token="user-refresh-1",
            expires_at=1234567890,
            token_type="bearer",
        )
    )
    store.save_user_session(
        UserSession(
            access_token="user-access-2",
            refresh_token="user-refresh-2",
            expires_at=2234567890,
            token_type="bearer",
        )
    )

    assert store.load_user_session() == UserSession(
        access_token="user-access-2",
        refresh_token="user-refresh-2",
        expires_at=2234567890,
        token_type="bearer",
    )


def test_auth_store_round_trips_drive_grant(tmp_path: Path) -> None:
    db_path = tmp_path / "sync.db"
    store = AuthStore(db_path)
    grant = DriveGrant(
        drive_id="drive-1",
        subject_id="sp-1",
        role_id="manageable",
        granted_at=1234567890,
    )

    store.save_drive_grant(grant)

    assert store.load_drive_grant("drive-1") == grant


def test_auth_store_lists_all_drive_grants(tmp_path: Path) -> None:
    db_path = tmp_path / "sync.db"
    store = AuthStore(db_path)
    first = DriveGrant(
        drive_id="drive-1",
        subject_id="sp-1",
        role_id="manageable",
        granted_at=111,
    )
    second = DriveGrant(
        drive_id="drive-2",
        subject_id="sp-1",
        role_id="viewable",
        granted_at=222,
    )

    store.save_drive_grant(first)
    store.save_drive_grant(second)

    assert store.list_drive_grants() == {
        "drive-1": first,
        "drive-2": second,
    }
