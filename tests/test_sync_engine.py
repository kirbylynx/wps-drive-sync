from pathlib import Path

from wps_drive_sync.config import (
    AppConfig,
    AuthConfig,
    RemoteConfig,
    SyncConfig,
    WatchConfig,
)
from wps_drive_sync.planner import RemoteFileInfo
from wps_drive_sync.state import StateStore, SyncStateRecord
from wps_drive_sync.sync_engine import sync_once


class FakeSyncClient:
    def __init__(self, remote_files: dict[str, RemoteFileInfo] | None = None) -> None:
        self.remote_files = remote_files or {}
        self.ensure_calls: list[tuple[str, str]] = []
        self.uploads: list[dict[str, str]] = []
        self.conflicts: list[dict[str, str]] = []
        self.deleted: list[tuple[str, str]] = []

    def ensure_folder_path(self, drive_id: str, remote_path: str) -> dict[str, str]:
        self.ensure_calls.append((drive_id, remote_path))
        return {"id": remote_path, "name": remote_path.rsplit("/", 1)[-1] or remote_path}

    def build_remote_index(self, drive_id: str, root_path: str) -> dict[str, RemoteFileInfo]:
        return dict(self.remote_files)

    def upload_relative_file(
        self,
        *,
        drive_id: str,
        root_path: str,
        relative_path: str,
        content: bytes,
        existing_file_id: str | None = None,
    ) -> dict[str, object]:
        self.uploads.append(
            {
                "drive_id": drive_id,
                "root_path": root_path,
                "relative_path": relative_path,
                "existing_file_id": existing_file_id or "",
                "content": content.decode("utf-8", errors="ignore"),
            }
        )
        return {
            "id": existing_file_id or "file-1",
            "name": Path(relative_path).name,
            "parent_id": "0",
            "version": 1,
            "mtime": 200,
        }

    def upload_conflict_copy(
        self,
        *,
        drive_id: str,
        root_path: str,
        relative_path: str,
        content: bytes,
    ) -> dict[str, object]:
        self.conflicts.append(
            {
                "drive_id": drive_id,
                "root_path": root_path,
                "relative_path": relative_path,
            }
        )
        return {"id": "conflict-1", "name": Path(relative_path).name, "parent_id": "0"}

    def delete_file(self, drive_id: str, file_id: str) -> None:
        self.deleted.append((drive_id, file_id))


def make_config(tmp_path: Path, watch_path: Path) -> AppConfig:
    return AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=120,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(watch_path)], recursive=True, debounce_seconds=1.0),
    )


def test_sync_once_bootstraps_remote_tree_and_uploads_new_files(tmp_path: Path) -> None:
    watch_path = tmp_path / "watch"
    watch_path.mkdir()
    (watch_path / "report.docx").write_bytes(b"hello world")

    config = make_config(tmp_path, watch_path)
    client = FakeSyncClient()
    store = StateStore(tmp_path / "sync.db")

    result = sync_once(config, client, store)

    assert result.created == 1
    assert ("drive-1", "team/docs") in client.ensure_calls
    assert ("drive-1", "team/docs/__local_sync_conflicts__") in client.ensure_calls
    assert client.uploads[0]["relative_path"] == "report.docx"
    assert store.get("report.docx").status == "SYNCED"


def test_sync_once_recycles_remote_file_when_local_file_disappears(tmp_path: Path) -> None:
    watch_path = tmp_path / "watch"
    watch_path.mkdir()
    config = make_config(tmp_path, watch_path)
    client = FakeSyncClient(
        remote_files={
            "report.docx": RemoteFileInfo("file-1", "report.docx", "0", 42, 10, "file", 3)
        }
    )
    store = StateStore(tmp_path / "sync.db")
    store.upsert(
        SyncStateRecord(
            local_path="report.docx",
            drive_id="drive-1",
            file_id="file-1",
            parent_id="0",
            remote_name="report.docx",
            local_size=42,
            local_mtime_ns=1,
            local_sha256="old-hash",
            remote_version=3,
            remote_mtime=10,
            last_sync_at=100,
            status="SYNCED",
        )
    )

    result = sync_once(config, client, store)

    assert result.recycled == 1
    assert client.deleted == [("drive-1", "file-1")]
    assert store.get("report.docx").status == "RECYCLED"


def test_sync_once_prefixes_same_relative_paths_from_multiple_watch_roots(tmp_path: Path) -> None:
    watch_alpha = tmp_path / "alpha"
    watch_beta = tmp_path / "beta"
    watch_alpha.mkdir()
    watch_beta.mkdir()
    (watch_alpha / "report.docx").write_text("alpha version", encoding="utf-8")
    (watch_beta / "report.docx").write_text("beta version", encoding="utf-8")

    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=120,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(watch_alpha), str(watch_beta)],
            recursive=True,
            debounce_seconds=1.0,
        ),
    )
    client = FakeSyncClient()
    store = StateStore(tmp_path / "sync.db")

    result = sync_once(config, client, store)

    assert result.created == 2
    assert sorted(
        (item["relative_path"], item["content"])
        for item in client.uploads
    ) == [
        ("alpha/report.docx", "alpha version"),
        ("beta/report.docx", "beta version"),
    ]
    assert store.get("alpha/report.docx").status == "SYNCED"
    assert store.get("beta/report.docx").status == "SYNCED"


def test_sync_once_fails_when_multiple_watch_roots_share_same_directory_name(tmp_path: Path) -> None:
    watch_root_one = tmp_path / "north" / "shared"
    watch_root_two = tmp_path / "south" / "shared"
    watch_root_one.mkdir(parents=True)
    watch_root_two.mkdir(parents=True)
    (watch_root_one / "report.docx").write_text("north", encoding="utf-8")
    (watch_root_two / "report.docx").write_text("south", encoding="utf-8")

    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=120,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(watch_root_one), str(watch_root_two)],
            recursive=True,
            debounce_seconds=1.0,
        ),
    )
    client = FakeSyncClient()
    store = StateStore(tmp_path / "sync.db")

    try:
        sync_once(config, client, store)
    except ValueError as exc:
        assert "duplicate watch root name" in str(exc)
    else:
        raise AssertionError("expected duplicate watch root names to fail")


def test_sync_once_does_not_repeat_conflict_when_local_and_remote_stay_unchanged(
    tmp_path: Path,
) -> None:
    watch_path = tmp_path / "watch"
    watch_path.mkdir()
    (watch_path / "report.docx").write_text("local changed", encoding="utf-8")

    config = make_config(tmp_path, watch_path)
    client = FakeSyncClient(
        remote_files={
            "report.docx": RemoteFileInfo("file-1", "report.docx", "0", 42, 20, "file", 4)
        }
    )
    store = StateStore(tmp_path / "sync.db")
    store.upsert(
        SyncStateRecord(
            local_path="report.docx",
            drive_id="drive-1",
            file_id="file-1",
            parent_id="0",
            remote_name="report.docx",
            local_size=11,
            local_mtime_ns=1,
            local_sha256="old-local-hash",
            remote_version=3,
            remote_mtime=10,
            last_sync_at=100,
            status="SYNCED",
        )
    )

    first_result = sync_once(config, client, store)
    second_result = sync_once(config, client, store)

    assert first_result.conflicted == 1
    assert second_result.conflicted == 0
    assert second_result.skipped == 1
    assert len(client.conflicts) == 1
    latest = store.get("report.docx")
    assert latest is not None
    assert latest.status == "CONFLICT"
    assert latest.remote_version == 4
