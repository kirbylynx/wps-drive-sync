from pathlib import Path

from wps_drive_sync.auth_store import AuthStore, DriveGrant
from wps_drive_sync.drive_grant_service import DriveGrantService


class StubDriveGrantClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def get_current_service_principal(self) -> dict[str, str]:
        self.calls.append(("get_current_service_principal", None))
        return {"id": "sp-1", "name": "Sync App"}

    def open_drive_link(
        self,
        *,
        drive_id: str,
        role_id: str,
        scope: str,
        opts: dict[str, object] | None = None,
    ) -> dict[str, object]:
        self.calls.append(
            (
                "open_drive_link",
                {
                    "drive_id": drive_id,
                    "role_id": role_id,
                    "scope": scope,
                    "opts": opts,
                },
            )
        )
        return {"code": 0}

    def batch_create_drive_permissions(
        self,
        *,
        drive_id: str,
        role_id: str,
        subjects: list[dict[str, object]],
        overwrite: bool = False,
    ) -> dict[str, object]:
        self.calls.append(
            (
                "batch_create_drive_permissions",
                {
                    "drive_id": drive_id,
                    "role_id": role_id,
                    "subjects": subjects,
                    "overwrite": overwrite,
                },
            )
        )
        return {"code": 0}


def test_drive_grant_service_opens_link_grants_permission_and_persists_state(
    tmp_path: Path,
) -> None:
    client = StubDriveGrantClient()
    store = AuthStore(tmp_path / "sync.db")
    service = DriveGrantService(client=client, store=store)

    grant = service.grant_drive(
        drive_id="drive-1",
        role_id="manageable",
        subject_type="service_principal",
        member_tag="app",
        scope="company",
        overwrite=True,
        granted_at=1234567890,
    )

    assert grant == DriveGrant(
        drive_id="drive-1",
        subject_id="sp-1",
        role_id="manageable",
        granted_at=1234567890,
    )
    assert store.load_drive_grant("drive-1") == grant
    assert client.calls == [
        ("get_current_service_principal", None),
        (
            "open_drive_link",
            {
                "drive_id": "drive-1",
                "role_id": "manageable",
                "scope": "company",
                "opts": None,
            },
        ),
        (
            "batch_create_drive_permissions",
            {
                "drive_id": "drive-1",
                "role_id": "manageable",
                "subjects": [
                    {
                        "subject_id": "sp-1",
                        "subject_type": "service_principal",
                        "member_tag": "app",
                    }
                ],
                "overwrite": True,
            },
        ),
    ]
