"""Resolve target drive ids from config values and doclib listings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


class DoclibResolutionError(Exception):
    """Base class for drive resolution failures."""


class DoclibNotFoundError(DoclibResolutionError):
    """Raised when no doclib matches the configured name."""


class DoclibAmbiguousError(DoclibResolutionError):
    """Raised when multiple doclibs match the configured name."""


class MissingDriveConfigurationError(DoclibResolutionError):
    """Raised when neither drive_id nor doclib_name is provided."""


@dataclass(slots=True)
class ResolvedDrive:
    drive_id: str
    doclib_name: str = ""


def resolve_drive(
    *,
    drive_id: str,
    doclib_name: str,
    list_doclibs: Callable[[], list[dict[str, str]]],
) -> ResolvedDrive:
    normalized_drive_id = drive_id.strip()
    normalized_doclib_name = doclib_name.strip()

    if normalized_drive_id:
        return ResolvedDrive(
            drive_id=normalized_drive_id,
            doclib_name=normalized_doclib_name,
        )
    if not normalized_doclib_name:
        raise MissingDriveConfigurationError(
            "Missing target drive: configure remote.drive_id or remote.doclib_name."
        )

    matches = [
        item
        for item in list_doclibs()
        if str(item.get("name", "")).strip() == normalized_doclib_name
    ]
    if not matches:
        raise DoclibNotFoundError(
            f"Doclib '{normalized_doclib_name}' was not found."
        )
    if len(matches) > 1:
        raise DoclibAmbiguousError(
            f"Doclib '{normalized_doclib_name}' matched multiple entries."
        )

    resolved_drive_id = str(matches[0].get("drive_id", "")).strip()
    if not resolved_drive_id:
        raise DoclibNotFoundError(
            f"Doclib '{normalized_doclib_name}' did not include a drive id."
        )
    return ResolvedDrive(
        drive_id=resolved_drive_id,
        doclib_name=normalized_doclib_name,
    )
