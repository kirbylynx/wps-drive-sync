import pytest

from wps_drive_sync.resolver import (
    DoclibAmbiguousError,
    DoclibNotFoundError,
    ResolvedDrive,
    resolve_drive,
)


def test_resolve_drive_prefers_configured_drive_id_without_listing_doclibs() -> None:
    calls = 0

    def list_doclibs():
        nonlocal calls
        calls += 1
        return []

    resolved = resolve_drive(
        drive_id="drive-1",
        doclib_name="Finance",
        list_doclibs=list_doclibs,
    )

    assert resolved == ResolvedDrive(drive_id="drive-1", doclib_name="Finance")
    assert calls == 0


def test_resolve_drive_uses_doclib_name_and_returns_unique_match() -> None:
    resolved = resolve_drive(
        drive_id="",
        doclib_name="Finance",
        list_doclibs=lambda: [
            {"name": "Finance", "drive_id": "drive-1"},
            {"name": "HR", "drive_id": "drive-2"},
        ],
    )

    assert resolved == ResolvedDrive(drive_id="drive-1", doclib_name="Finance")


def test_resolve_drive_raises_when_doclib_name_not_found() -> None:
    with pytest.raises(DoclibNotFoundError):
        resolve_drive(
            drive_id="",
            doclib_name="Finance",
            list_doclibs=lambda: [{"name": "HR", "drive_id": "drive-2"}],
        )


def test_resolve_drive_raises_when_doclib_name_is_ambiguous() -> None:
    with pytest.raises(DoclibAmbiguousError):
        resolve_drive(
            drive_id="",
            doclib_name="Finance",
            list_doclibs=lambda: [
                {"name": "Finance", "drive_id": "drive-1"},
                {"name": "Finance", "drive_id": "drive-2"},
            ],
        )
