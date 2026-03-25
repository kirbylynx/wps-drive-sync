"""Single-run sync orchestration."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import time
from typing import Protocol

from wps_drive_sync.bootstrap import bootstrap_remote_tree
from wps_drive_sync.config import AppConfig
from wps_drive_sync.planner import LocalFileInfo, PlannedActionType, SyncPlanner
from wps_drive_sync.state import StateStore, SyncStateRecord


class SupportsSyncOperations(Protocol):
    def ensure_folder_path(self, drive_id: str, remote_path: str) -> dict[str, str]: ...

    def build_remote_index(self, drive_id: str, root_path: str) -> dict[str, object]: ...

    def upload_relative_file(
        self,
        *,
        drive_id: str,
        root_path: str,
        relative_path: str,
        content: bytes,
        existing_file_id: str | None = None,
    ) -> dict[str, object]: ...

    def upload_conflict_copy(
        self,
        *,
        drive_id: str,
        root_path: str,
        relative_path: str,
        content: bytes,
    ) -> dict[str, object]: ...

    def delete_file(self, drive_id: str, file_id: str) -> None: ...


@dataclass(slots=True)
class SyncRunResult:
    created: int = 0
    updated: int = 0
    recycled: int = 0
    conflicted: int = 0
    skipped: int = 0


@dataclass(frozen=True, slots=True)
class WatchRoot:
    path: Path
    prefix: str


def sync_once(config: AppConfig, client: SupportsSyncOperations, store: StateStore) -> SyncRunResult:
    bootstrap_remote_tree(config, client)
    local_files = _scan_local_files(config)
    remote_files = client.build_remote_index(config.remote.drive_id, config.remote.root_path)
    planner = SyncPlanner()
    actions = planner.plan(local_files, remote_files, store.list_all())
    run_result = SyncRunResult()

    for action in actions:
        if action.action_type is PlannedActionType.CREATE:
            assert action.local is not None
            _upload_and_persist(config, client, store, action.local, None)
            run_result.created += 1
        elif action.action_type is PlannedActionType.UPDATE:
            assert action.local is not None
            assert action.state is not None
            _upload_and_persist(config, client, store, action.local, action.state.file_id)
            run_result.updated += 1
        elif action.action_type is PlannedActionType.RECYCLE:
            assert action.state is not None
            client.delete_file(config.remote.drive_id, action.state.file_id)
            recycled = SyncStateRecord(
                local_path=action.state.local_path,
                drive_id=action.state.drive_id,
                file_id=action.state.file_id,
                parent_id=action.state.parent_id,
                remote_name=action.state.remote_name,
                local_size=action.state.local_size,
                local_mtime_ns=action.state.local_mtime_ns,
                local_sha256=action.state.local_sha256,
                remote_version=action.state.remote_version,
                remote_mtime=action.state.remote_mtime,
                last_sync_at=int(time.time()),
                status="RECYCLED",
            )
            store.upsert(recycled)
            run_result.recycled += 1
        elif action.action_type is PlannedActionType.CONFLICT:
            assert action.local is not None
            assert action.remote is not None
            content = _read_local_bytes(action.local)
            client.upload_conflict_copy(
                drive_id=config.remote.drive_id,
                root_path=config.remote.root_path,
                relative_path=action.local.relative_path,
                content=content,
            )
            conflict_state = action.state
            assert conflict_state is not None
            store.upsert(
                SyncStateRecord(
                    local_path=conflict_state.local_path,
                    drive_id=conflict_state.drive_id,
                    file_id=conflict_state.file_id,
                    parent_id=conflict_state.parent_id,
                    remote_name=conflict_state.remote_name,
                    local_size=action.local.size,
                    local_mtime_ns=action.local.mtime_ns,
                    local_sha256=action.local.sha256,
                    remote_version=action.remote.version,
                    remote_mtime=action.remote.mtime,
                    last_sync_at=int(time.time()),
                    status="CONFLICT",
                )
            )
            run_result.conflicted += 1
        else:
            run_result.skipped += 1

    return run_result


def _scan_local_files(config: AppConfig) -> dict[str, LocalFileInfo]:
    local_files: dict[str, LocalFileInfo] = {}
    for watch_root in _build_watch_roots(config):
        watch_path = watch_root.path
        if not watch_path.exists():
            continue
        files = watch_path.rglob("*") if config.watch.recursive else watch_path.glob("*")
        for file_path in files:
            if file_path.is_file():
                base_relative_path = file_path.relative_to(watch_path).as_posix()
                relative_path = _apply_watch_prefix(watch_root.prefix, base_relative_path)
                content = file_path.read_bytes()
                stat = file_path.stat()
                local_files[relative_path] = LocalFileInfo(
                    relative_path=relative_path,
                    size=stat.st_size,
                    mtime_ns=stat.st_mtime_ns,
                    sha256=hashlib.sha256(content).hexdigest(),
                    source_path=str(file_path),
                )
    return local_files


def _build_watch_roots(config: AppConfig) -> list[WatchRoot]:
    watch_paths = [Path(watch_path_text) for watch_path_text in config.watch.paths]
    if len(watch_paths) <= 1:
        return [WatchRoot(path=watch_path, prefix="") for watch_path in watch_paths]

    names: set[str] = set()
    watch_roots: list[WatchRoot] = []
    for watch_path in watch_paths:
        prefix = watch_path.name.strip()
        if not prefix:
            raise ValueError(f"invalid watch root path: {watch_path}")
        if prefix in names:
            raise ValueError(f"duplicate watch root name: {prefix}")
        names.add(prefix)
        watch_roots.append(WatchRoot(path=watch_path, prefix=prefix))
    return watch_roots


def _apply_watch_prefix(prefix: str, relative_path: str) -> str:
    if not prefix:
        return relative_path
    return f"{prefix}/{relative_path}"


def _read_local_bytes(local: LocalFileInfo) -> bytes:
    if local.source_path:
        return Path(local.source_path).read_bytes()
    raise FileNotFoundError(local.relative_path)


def _upload_and_persist(
    config: AppConfig,
    client: SupportsSyncOperations,
    store: StateStore,
    local: LocalFileInfo,
    existing_file_id: str | None,
) -> None:
    uploaded = client.upload_relative_file(
        drive_id=config.remote.drive_id,
        root_path=config.remote.root_path,
        relative_path=local.relative_path,
        content=_read_local_bytes(local),
        existing_file_id=existing_file_id,
    )
    store.upsert(
        SyncStateRecord(
            local_path=local.relative_path,
            drive_id=config.remote.drive_id,
            file_id=str(uploaded["id"]),
            parent_id=str(uploaded.get("parent_id", "0")),
            remote_name=str(uploaded.get("name", Path(local.relative_path).name)),
            local_size=local.size,
            local_mtime_ns=local.mtime_ns,
            local_sha256=local.sha256,
            remote_version=int(uploaded.get("version", 0)),
            remote_mtime=int(uploaded.get("mtime", int(time.time()))),
            last_sync_at=int(time.time()),
            status="SYNCED",
        )
    )
