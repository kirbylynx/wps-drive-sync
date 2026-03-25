"""Drive grant workflow helpers."""

from __future__ import annotations

from dataclasses import dataclass
from time import time
from typing import Any, Protocol

from wps_drive_sync.auth_store import AuthStore, DriveGrant


class SupportsDriveGrantClient(Protocol):
    def get_current_service_principal(self) -> dict[str, Any]: ...

    def open_drive_link(
        self,
        *,
        drive_id: str,
        role_id: str,
        scope: str,
        opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def batch_create_drive_permissions(
        self,
        *,
        drive_id: str,
        role_id: str,
        subjects: list[dict[str, Any]],
        overwrite: bool = False,
    ) -> dict[str, Any]: ...


@dataclass(slots=True)
class DriveGrantService:
    client: SupportsDriveGrantClient
    store: AuthStore

    def grant_drive(
        self,
        *,
        drive_id: str,
        role_id: str,
        subject_type: str,
        member_tag: str,
        scope: str,
        overwrite: bool = False,
        open_link_opts: dict[str, Any] | None = None,
        granted_at: int | None = None,
    ) -> DriveGrant:
        principal = self.client.get_current_service_principal()
        subject_id = str(principal["id"])

        self.client.open_drive_link(
            drive_id=drive_id,
            role_id=role_id,
            scope=scope,
            opts=open_link_opts,
        )
        self.client.batch_create_drive_permissions(
            drive_id=drive_id,
            role_id=role_id,
            subjects=[
                {
                    "subject_id": subject_id,
                    "subject_type": subject_type,
                    "member_tag": member_tag,
                }
            ],
            overwrite=overwrite,
        )

        grant = DriveGrant(
            drive_id=drive_id,
            subject_id=subject_id,
            role_id=role_id,
            granted_at=granted_at if granted_at is not None else int(time()),
        )
        self.store.save_drive_grant(grant)
        return grant
