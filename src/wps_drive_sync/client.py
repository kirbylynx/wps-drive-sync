"""Minimal WPS OpenAPI client."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx

from wps_drive_sync.auth import KsoSigner
from wps_drive_sync.planner import RemoteFileInfo


class SupportsToken(Protocol):
    def get_token(self, *, force_refresh: bool = False, now=None) -> str: ...


class WpsClient:
    """Wrap the WPS APIs used by the sync service."""

    def __init__(
        self,
        *,
        base_url: str,
        token_provider: SupportsToken,
        http_client: httpx.Client | None = None,
        signer: KsoSigner | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token_provider = token_provider
        self._http_client = http_client or httpx.Client(base_url=self._base_url)
        self._signer = signer

    def upload_new_file(
        self,
        *,
        drive_id: str,
        parent_id: str,
        name: str,
        content: bytes,
        existing_file_id: str | None = None,
    ) -> dict[str, Any]:
        request_upload_path = f"/v7/drives/{drive_id}/files/{parent_id}/request_upload"
        request_payload = {
            "name": name,
            "size": len(content),
            "hashes": [
                {"sum": hashlib.md5(content).hexdigest(), "type": "md5"},
                {"sum": hashlib.sha256(content).hexdigest(), "type": "sha256"},
            ],
        }
        if existing_file_id is not None:
            request_payload["file_id"] = existing_file_id
        request_upload_data = self._request_json(
            "POST",
            request_upload_path,
            payload=request_payload,
        )
        upload_id = request_upload_data["upload_id"]
        store_request = request_upload_data["store_request"]
        storage_request_uri = self._build_request_uri(store_request["url"])
        storage_headers = self._build_headers(
            method=str(store_request["method"]),
            request_uri=storage_request_uri,
            body=content,
            content_type="application/octet-stream",
            force_token_refresh=False,
        )
        storage_response = self._http_client.put(
            store_request["url"],
            content=content,
            headers=storage_headers,
        )
        storage_response.raise_for_status()

        commit_path = f"/v7/drives/{drive_id}/files/{parent_id}/commit_upload"
        commit_payload = {"upload_id": upload_id}
        return self._request_json("POST", commit_path, payload=commit_payload)

    def delete_file(self, drive_id: str, file_id: str) -> None:
        delete_path = f"/v7/drives/{drive_id}/files/{file_id}/delete"
        self._request_json("POST", delete_path)

    def list_deleted_files(self, drive_id: str) -> list[dict[str, Any]]:
        response = self._request_json(
            "GET",
            "/v7/deleted_files",
            query={"drive_id": drive_id, "page_num": 1, "page_size": 100},
        )
        return list(response.get("items", []))

    def restore_deleted_file(self, file_id: str) -> None:
        self._request_json("POST", f"/v7/deleted_files/{file_id}/restore")

    def batch_delete_deleted_files(
        self,
        file_ids: list[str],
        *,
        delete_type: str,
    ) -> None:
        self._request_json(
            "POST",
            "/v7/deleted_files/batch_delete",
            payload={"file_ids": file_ids, "delete_type": delete_type},
        )

    def list_doclibs(self) -> list[dict[str, Any]]:
        response = self._request_json(
            "GET",
            "/v7/doclibs",
            query={"page_num": 1, "page_size": 100},
        )
        items = list(response.get("items", []))
        normalized: list[dict[str, Any]] = []
        for item in items:
            drive = item.get("drive", {})
            group = item.get("group", {})
            drive_id = str(drive.get("id", ""))
            group_id = str(group.get("id", ""))
            name = str(drive.get("name") or group.get("name") or item.get("name", ""))
            normalized.append(
                {
                    "name": name,
                    "drive_id": drive_id,
                    "group_id": group_id,
                }
            )
        return normalized

    def get_current_service_principal(self) -> dict[str, Any]:
        return self._request_json(
            "GET",
            "/v7/service_principals/current",
            content_type_override="application/json",
        )

    def open_drive_link(
        self,
        *,
        drive_id: str,
        role_id: str,
        scope: str,
        opts: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if opts is not None:
            payload["opts"] = opts
        payload["role_id"] = role_id
        payload["scope"] = scope
        return self._request_json(
            "POST",
            f"/v7/drives/{drive_id}/open_link",
            payload=payload,
        )

    def batch_create_drive_permissions(
        self,
        *,
        drive_id: str,
        role_id: str,
        subjects: list[dict[str, Any]],
        overwrite: bool = False,
    ) -> dict[str, Any]:
        return self._request_json(
            "POST",
            f"/v7/drives/{drive_id}/permissions/batch_create",
            payload={
                "overwrite": overwrite,
                "role_id": role_id,
                "subjects": subjects,
            },
        )

    def upload_relative_file(
        self,
        *,
        drive_id: str,
        root_path: str,
        relative_path: str,
        content: bytes,
        existing_file_id: str | None = None,
    ) -> dict[str, Any]:
        parent_relative = Path(relative_path).parent.as_posix()
        remote_parent_path = root_path
        if parent_relative != ".":
            remote_parent_path = f"{root_path}/{parent_relative}".strip("/")
        parent = self.ensure_folder_path(drive_id, remote_parent_path)
        return self.upload_new_file(
            drive_id=drive_id,
            parent_id=str(parent["id"]),
            name=Path(relative_path).name,
            content=content,
            existing_file_id=existing_file_id,
        )

    def ensure_folder_path(self, drive_id: str, remote_path: str) -> dict[str, str]:
        parent_id = "0"
        last_folder = {"id": "0", "name": ""}
        for segment in self._split_path(remote_path):
            children = self._list_children(drive_id, parent_id)
            folder = next(
                (
                    item
                    for item in children
                    if item.get("name") == segment and item.get("type") == "folder"
                ),
                None,
            )
            if folder is None:
                folder = self._request_json(
                    "POST",
                    f"/v7/drives/{drive_id}/files/{parent_id}/create",
                    payload={"name": segment, "file_type": "folder"},
                )
            parent_id = str(folder["id"])
            last_folder = {"id": parent_id, "name": str(folder.get("name", segment))}
        return last_folder

    def build_remote_index(self, drive_id: str, root_path: str) -> dict[str, RemoteFileInfo]:
        root_folder = self.ensure_folder_path(drive_id, root_path)
        return self._walk_remote_tree(drive_id, str(root_folder["id"]))

    def upload_conflict_copy(
        self,
        *,
        drive_id: str,
        root_path: str,
        relative_path: str,
        content: bytes,
    ) -> dict[str, Any]:
        conflict_folder = self.ensure_folder_path(
            drive_id,
            f"{root_path}/__local_sync_conflicts__",
        )
        conflict_name = f"{Path(relative_path).name}.conflict"
        return self.upload_new_file(
            drive_id=drive_id,
            parent_id=str(conflict_folder["id"]),
            name=conflict_name,
            content=content,
        )

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
        force_token_refresh: bool = False,
        content_type_override: str | None = None,
    ) -> dict[str, Any]:
        content_type = content_type_override or (
            "application/json" if payload is not None else ""
        )
        body = (
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if payload is not None
            else None
        )
        request_uri = path
        if query:
            request_uri = f"{path}?{httpx.QueryParams(query)}"
        headers = self._build_headers(
            method=method,
            request_uri=request_uri,
            body=body,
            content_type=content_type,
            force_token_refresh=force_token_refresh,
        )
        response = self._http_client.request(
            method,
            f"{self._base_url}{path}",
            content=body,
            headers=headers,
            params=query,
        )
        if response.status_code == 401 and not force_token_refresh:
            return self._request_json(
                method,
                path,
                payload=payload,
                query=query,
                force_token_refresh=True,
            )
        response.raise_for_status()
        raw = response.json()
        if isinstance(raw, dict) and "data" in raw:
            return raw["data"]
        return raw

    def _list_children(self, drive_id: str, parent_id: str) -> list[dict[str, Any]]:
        response = self._request_json(
            "GET",
            f"/v7/drives/{drive_id}/files/{parent_id}/children",
            query={"page_num": 1, "page_size": 100},
        )
        return list(response.get("items", []))

    def _walk_remote_tree(
        self,
        drive_id: str,
        parent_id: str,
        prefix: str = "",
    ) -> dict[str, RemoteFileInfo]:
        remote_index: dict[str, RemoteFileInfo] = {}
        for item in self._list_children(drive_id, parent_id):
            name = str(item["name"])
            relative_path = f"{prefix}{name}" if not prefix else f"{prefix}/{name}"
            if item.get("type") == "folder":
                remote_index.update(
                    self._walk_remote_tree(drive_id, str(item["id"]), relative_path)
                )
                continue
            remote_index[relative_path] = RemoteFileInfo(
                file_id=str(item["id"]),
                name=name,
                parent_id=str(item.get("parent_id", parent_id)),
                size=int(item.get("size", 0)),
                mtime=int(item.get("mtime", 0)),
                file_type=str(item.get("type", "file")),
                version=int(item.get("version", 0)),
            )
        return remote_index

    @staticmethod
    def _split_path(value: str) -> list[str]:
        return [segment for segment in value.strip("/").split("/") if segment]

    @staticmethod
    def _build_request_uri(url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme and parts.netloc:
            return parts.path + (f"?{parts.query}" if parts.query else "")
        return url

    def _build_headers(
        self,
        *,
        method: str,
        request_uri: str,
        body: bytes | None,
        content_type: str,
        force_token_refresh: bool,
    ) -> dict[str, str]:
        headers = {
            "Authorization": (
                f"Bearer {self._token_provider.get_token(force_refresh=force_token_refresh)}"
            ),
        }
        if content_type:
            headers["Content-Type"] = content_type
        if self._signer is not None:
            headers.update(
                self._signer.sign(
                    method=method,
                    request_uri=request_uri,
                    content_type=content_type,
                    request_body=body or b"",
                )
            )
        return headers
