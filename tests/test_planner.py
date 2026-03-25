from wps_drive_sync.planner import (
    LocalFileInfo,
    PlannedActionType,
    RemoteFileInfo,
    SyncPlanner,
)
from wps_drive_sync.state import SyncStateRecord


def test_planner_creates_when_local_file_has_no_remote_or_state() -> None:
    planner = SyncPlanner()
    local_files = {
        "docs/report.docx": LocalFileInfo(
            relative_path="docs/report.docx",
            size=10,
            mtime_ns=1,
            sha256="hash-1",
        )
    }

    actions = planner.plan(local_files, {}, {})

    assert [action.action_type for action in actions] == [PlannedActionType.CREATE]


def test_planner_updates_when_local_changed_and_remote_unchanged() -> None:
    planner = SyncPlanner()
    local = LocalFileInfo("docs/report.docx", 20, 2, "hash-2")
    remote = RemoteFileInfo("file-1", "report.docx", "0", 10, 10, "file", 3)
    state = SyncStateRecord(
        local_path="docs/report.docx",
        drive_id="drive-1",
        file_id="file-1",
        parent_id="0",
        remote_name="report.docx",
        local_size=10,
        local_mtime_ns=1,
        local_sha256="hash-1",
        remote_version=3,
        remote_mtime=10,
        last_sync_at=100,
        status="SYNCED",
    )

    actions = planner.plan({"docs/report.docx": local}, {"docs/report.docx": remote}, {state.local_path: state})

    assert [action.action_type for action in actions] == [PlannedActionType.UPDATE]


def test_planner_recycles_when_local_file_disappears() -> None:
    planner = SyncPlanner()
    remote = RemoteFileInfo("file-1", "report.docx", "0", 10, 10, "file", 3)
    state = SyncStateRecord(
        local_path="docs/report.docx",
        drive_id="drive-1",
        file_id="file-1",
        parent_id="0",
        remote_name="report.docx",
        local_size=10,
        local_mtime_ns=1,
        local_sha256="hash-1",
        remote_version=3,
        remote_mtime=10,
        last_sync_at=100,
        status="SYNCED",
    )

    actions = planner.plan({}, {"docs/report.docx": remote}, {state.local_path: state})

    assert [action.action_type for action in actions] == [PlannedActionType.RECYCLE]


def test_planner_marks_conflict_when_local_and_remote_changed() -> None:
    planner = SyncPlanner()
    local = LocalFileInfo("docs/report.docx", 20, 2, "hash-2")
    remote = RemoteFileInfo("file-1", "report.docx", "0", 10, 11, "file", 4)
    state = SyncStateRecord(
        local_path="docs/report.docx",
        drive_id="drive-1",
        file_id="file-1",
        parent_id="0",
        remote_name="report.docx",
        local_size=10,
        local_mtime_ns=1,
        local_sha256="hash-1",
        remote_version=3,
        remote_mtime=10,
        last_sync_at=100,
        status="SYNCED",
    )

    actions = planner.plan({"docs/report.docx": local}, {"docs/report.docx": remote}, {state.local_path: state})

    assert [action.action_type for action in actions] == [PlannedActionType.CONFLICT]
