from pathlib import Path

from wps_drive_sync.state import StateStore, SyncStateRecord


def test_state_store_round_trips_records(tmp_path: Path) -> None:
    db_path = tmp_path / "sync.db"
    store = StateStore(db_path)
    record = SyncStateRecord(
        local_path="docs/report.docx",
        drive_id="drive-1",
        file_id="file-1",
        parent_id="0",
        remote_name="report.docx",
        local_size=42,
        local_mtime_ns=123456,
        local_sha256="abc123",
        remote_version=3,
        remote_mtime=999,
        last_sync_at=111,
        status="SYNCED",
    )

    store.upsert(record)
    loaded = store.get("docs/report.docx")

    assert loaded == record
    assert store.list_all() == {"docs/report.docx": record}
