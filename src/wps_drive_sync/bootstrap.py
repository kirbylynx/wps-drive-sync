"""Remote bootstrap helpers."""

from __future__ import annotations

from typing import Protocol

from wps_drive_sync.config import AppConfig


class SupportsEnsureFolderPath(Protocol):
    def ensure_folder_path(self, drive_id: str, remote_path: str) -> dict[str, str]: ...


def bootstrap_remote_tree(config: AppConfig, client: SupportsEnsureFolderPath) -> dict[str, dict[str, str]]:
    root = client.ensure_folder_path(config.remote.drive_id, config.remote.root_path)
    conflicts = client.ensure_folder_path(
        config.remote.drive_id,
        f"{config.remote.root_path}/__local_sync_conflicts__",
    )
    return {"root": root, "conflicts": conflicts}
