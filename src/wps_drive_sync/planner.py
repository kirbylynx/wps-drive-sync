"""Sync action planning."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from wps_drive_sync.state import SyncStateRecord


@dataclass(slots=True)
class LocalFileInfo:
    relative_path: str
    size: int
    mtime_ns: int
    sha256: str
    source_path: str = ""


@dataclass(slots=True)
class RemoteFileInfo:
    file_id: str
    name: str
    parent_id: str
    size: int
    mtime: int
    file_type: str
    version: int


class PlannedActionType(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    RECYCLE = "recycle"
    CONFLICT = "conflict"
    SKIP = "skip"


@dataclass(slots=True)
class PlannedAction:
    relative_path: str
    action_type: PlannedActionType
    local: LocalFileInfo | None = None
    remote: RemoteFileInfo | None = None
    state: SyncStateRecord | None = None


class SyncPlanner:
    """Compare local, remote, and stored sync state."""

    def plan(
        self,
        local_files: dict[str, LocalFileInfo],
        remote_files: dict[str, RemoteFileInfo],
        states: dict[str, SyncStateRecord],
    ) -> list[PlannedAction]:
        actions: list[PlannedAction] = []
        all_paths = sorted(set(local_files) | set(remote_files) | set(states))

        for relative_path in all_paths:
            local = local_files.get(relative_path)
            remote = remote_files.get(relative_path)
            state = states.get(relative_path)

            if local is not None and state is None and remote is None:
                actions.append(
                    PlannedAction(relative_path, PlannedActionType.CREATE, local=local)
                )
                continue

            if local is None and state is not None and remote is not None:
                actions.append(
                    PlannedAction(
                        relative_path,
                        PlannedActionType.RECYCLE,
                        remote=remote,
                        state=state,
                    )
                )
                continue

            if local is not None and state is not None and remote is not None:
                local_changed = (
                    local.size != state.local_size
                    or local.mtime_ns != state.local_mtime_ns
                    or local.sha256 != state.local_sha256
                )
                remote_changed = (
                    remote.version != state.remote_version
                    or remote.mtime != state.remote_mtime
                )
                if local_changed and remote_changed:
                    actions.append(
                        PlannedAction(
                            relative_path,
                            PlannedActionType.CONFLICT,
                            local=local,
                            remote=remote,
                            state=state,
                        )
                    )
                elif local_changed:
                    actions.append(
                        PlannedAction(
                            relative_path,
                            PlannedActionType.UPDATE,
                            local=local,
                            remote=remote,
                            state=state,
                        )
                    )
                else:
                    actions.append(
                        PlannedAction(
                            relative_path,
                            PlannedActionType.SKIP,
                            local=local,
                            remote=remote,
                            state=state,
                        )
                    )
                continue

            if local is not None and remote is None:
                actions.append(
                    PlannedAction(
                        relative_path,
                        PlannedActionType.CREATE,
                        local=local,
                        state=state,
                    )
                )

        return actions
