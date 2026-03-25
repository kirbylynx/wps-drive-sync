import hashlib

import httpx

from wps_drive_sync.auth import KsoSigner
from wps_drive_sync.client import WpsClient


class StubTokenProvider:
    def get_token(self, *, force_refresh: bool = False, now=None) -> str:
        return "token-1"


class RecordingTokenProvider:
    def __init__(self) -> None:
        self.calls: list[bool] = []

    def get_token(self, *, force_refresh: bool = False, now=None) -> str:
        self.calls.append(force_refresh)
        return "token-2" if force_refresh else "token-1"


def test_upload_new_file_performs_request_upload_store_put_and_commit() -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url), request.content.decode("utf-8", errors="ignore")))
        if request.url.path == "/v7/drives/drive-1/files/0/request_upload":
            payload = request.read().decode("utf-8")
            assert "report.docx" in payload
            assert hashlib.sha256(b"hello world").hexdigest() in payload
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "msg": "ok",
                    "data": {
                        "upload_id": "upload-1",
                        "store_request": {
                            "method": "PUT",
                            "url": "https://storage.example/upload-1",
                        },
                    },
                },
            )
        if request.url.host == "storage.example":
            assert request.content == b"hello world"
            assert request.headers["Authorization"] == "Bearer token-1"
            assert request.headers["Content-Type"] == "application/octet-stream"
            assert request.headers["X-Kso-Date"]
            assert request.headers["X-Kso-Authorization"].startswith("KSO-1 app-id:")
            return httpx.Response(200)
        if request.url.path == "/v7/drives/drive-1/files/0/commit_upload":
            assert request.read() == b'{"upload_id":"upload-1"}'
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"id": "file-1", "name": "report.docx"}},
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        signer=KsoSigner(access_key="app-id", secret_key="app-key"),
    )

    uploaded = client.upload_new_file(
        drive_id="drive-1",
        parent_id="0",
        name="report.docx",
        content=b"hello world",
    )

    assert uploaded["id"] == "file-1"
    assert [method for method, _, _ in seen] == ["POST", "PUT", "POST"]


def test_delete_file_calls_normal_delete_endpoint() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path))
        return httpx.Response(200, json={"code": 0, "msg": "ok"})

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    client.delete_file("drive-1", "file-1")

    assert requests == [("POST", "/v7/drives/drive-1/files/file-1/delete")]


def test_list_deleted_files_queries_recycle_bin() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path, request.url.query))
        return httpx.Response(
            200,
            json={"code": 0, "msg": "ok", "data": {"items": [{"id": "deleted-1"}]}},
        )

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    deleted = client.list_deleted_files("drive-1")

    assert deleted == [{"id": "deleted-1"}]
    assert requests == [
        (
            "GET",
            "/v7/deleted_files",
            b"drive_id=drive-1&page_num=1&page_size=100",
        )
    ]


def test_restore_deleted_file_calls_restore_endpoint() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path))
        return httpx.Response(200, json={"code": 0, "msg": "ok"})

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    client.restore_deleted_file("file-1")

    assert requests == [("POST", "/v7/deleted_files/file-1/restore")]


def test_batch_delete_deleted_files_calls_recycle_delete_endpoint() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path, request.read()))
        return httpx.Response(200, json={"code": 0, "msg": "ok"})

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    client.batch_delete_deleted_files(["file-1", "file-2"], delete_type="second")

    assert requests == [
        (
            "POST",
            "/v7/deleted_files/batch_delete",
            b'{"file_ids":["file-1","file-2"],"delete_type":"second"}',
        )
    ]


def test_ensure_folder_path_creates_missing_segments_sequentially() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path, request.url.query, request.read()))
        if request.url.path == "/v7/drives/drive-1/files/0/children":
            return httpx.Response(200, json={"code": 0, "msg": "ok", "data": {"items": []}})
        if request.url.path == "/v7/drives/drive-1/files/0/create":
            assert request.read() == b'{"name":"team","file_type":"folder"}'
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"id": "folder-team", "name": "team"}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-team/children":
            return httpx.Response(200, json={"code": 0, "msg": "ok", "data": {"items": []}})
        if request.url.path == "/v7/drives/drive-1/files/folder-team/create":
            assert request.read() == b'{"name":"docs","file_type":"folder"}'
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"id": "folder-docs", "name": "docs"}},
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    folder = client.ensure_folder_path("drive-1", "team/docs")

    assert folder == {"id": "folder-docs", "name": "docs"}
    assert requests == [
        ("GET", "/v7/drives/drive-1/files/0/children", b"page_num=1&page_size=100", b""),
        (
            "POST",
            "/v7/drives/drive-1/files/0/create",
            b"",
            b'{"name":"team","file_type":"folder"}',
        ),
        (
            "GET",
            "/v7/drives/drive-1/files/folder-team/children",
            b"page_num=1&page_size=100",
            b"",
        ),
        (
            "POST",
            "/v7/drives/drive-1/files/folder-team/create",
            b"",
            b'{"name":"docs","file_type":"folder"}',
        ),
    ]


def test_upload_relative_file_uses_resolved_parent_folder() -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, request.url.query, request.read()))
        if request.url.path == "/v7/drives/drive-1/files/0/children":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"items": [{"id": "folder-team", "name": "team", "type": "folder"}]}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-team/children":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"items": [{"id": "folder-docs", "name": "docs", "type": "folder"}]}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-docs/children":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"items": [{"id": "folder-nested", "name": "nested", "type": "folder"}]}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-nested/request_upload":
            expected_hashes = (
                b'{"name":"report.docx","size":11,"hashes":[{"sum":"'
                + hashlib.md5(b"hello world").hexdigest().encode("utf-8")
                + b'","type":"md5"},{"sum":"'
                + hashlib.sha256(b"hello world").hexdigest().encode("utf-8")
                + b'","type":"sha256"}]}'
            )
            assert request.read() == expected_hashes
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "msg": "ok",
                    "data": {
                        "upload_id": "upload-2",
                        "store_request": {"method": "PUT", "url": "https://storage.example/upload-2"},
                    },
                },
            )
        if request.url.host == "storage.example":
            return httpx.Response(200)
        if request.url.path == "/v7/drives/drive-1/files/folder-nested/commit_upload":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"id": "file-2", "name": "report.docx"}},
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    uploaded = client.upload_relative_file(
        drive_id="drive-1",
        root_path="team/docs",
        relative_path="nested/report.docx",
        content=b"hello world",
    )

    assert uploaded["id"] == "file-2"
    assert [method for method, _, _, _ in seen] == ["GET", "GET", "GET", "POST", "PUT", "POST"]
    assert [query for method, _, query, _ in seen if method == "GET"] == [
        b"page_num=1&page_size=100",
        b"page_num=1&page_size=100",
        b"page_num=1&page_size=100",
    ]


def test_upload_relative_file_passes_existing_file_id_for_updates() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v7/drives/drive-1/files/0/children":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"items": [{"id": "folder-team", "name": "team", "type": "folder"}]}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-team/children":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"items": [{"id": "folder-docs", "name": "docs", "type": "folder"}]}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-docs/request_upload":
            assert request.read() == (
                b'{"name":"report.docx","size":11,"hashes":[{"sum":"'
                + hashlib.md5(b"hello world").hexdigest().encode("utf-8")
                + b'","type":"md5"},{"sum":"'
                + hashlib.sha256(b"hello world").hexdigest().encode("utf-8")
                + b'","type":"sha256"}],"file_id":"file-1"}'
            )
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "msg": "ok",
                    "data": {
                        "upload_id": "upload-3",
                        "store_request": {"method": "PUT", "url": "https://storage.example/upload-3"},
                    },
                },
            )
        if request.url.host == "storage.example":
            return httpx.Response(200)
        if request.url.path == "/v7/drives/drive-1/files/folder-docs/commit_upload":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"id": "file-1", "name": "report.docx"}},
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    uploaded = client.upload_relative_file(
        drive_id="drive-1",
        root_path="team/docs",
        relative_path="report.docx",
        content=b"hello world",
        existing_file_id="file-1",
    )

    assert uploaded["id"] == "file-1"


def test_build_remote_index_recurses_from_root_path() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v7/drives/drive-1/files/0/children":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"items": [{"id": "folder-team", "name": "team", "type": "folder"}]}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-team/children":
            return httpx.Response(
                200,
                json={"code": 0, "msg": "ok", "data": {"items": [{"id": "folder-docs", "name": "docs", "type": "folder"}]}},
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-docs/children":
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "msg": "ok",
                    "data": {
                        "items": [
                            {"id": "file-1", "name": "report.docx", "parent_id": "folder-docs", "size": 10, "mtime": 20, "type": "file", "version": 3},
                            {"id": "folder-nested", "name": "nested", "parent_id": "folder-docs", "size": 0, "mtime": 21, "type": "folder", "version": 0},
                        ]
                    },
                },
            )
        if request.url.path == "/v7/drives/drive-1/files/folder-nested/children":
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "msg": "ok",
                    "data": {
                        "items": [
                            {"id": "file-2", "name": "nested.txt", "parent_id": "folder-nested", "size": 5, "mtime": 30, "type": "file", "version": 1}
                        ]
                    },
                },
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    remote_index = client.build_remote_index("drive-1", "team/docs")

    assert sorted(remote_index) == ["nested/nested.txt", "report.docx"]
    assert remote_index["report.docx"].file_id == "file-1"
    assert remote_index["nested/nested.txt"].file_id == "file-2"


def test_client_refreshes_token_and_retries_once_after_401() -> None:
    provider = RecordingTokenProvider()
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.headers.get("Authorization"))
        if len(requests) == 1:
            return httpx.Response(401, json={"code": 401, "msg": "expired"})
        return httpx.Response(200, json={"code": 0, "msg": "ok", "data": {"items": []}})

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=provider,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    deleted = client.list_deleted_files("drive-1")

    assert deleted == []
    assert provider.calls == [False, True]
    assert requests == ["Bearer token-1", "Bearer token-2"]


def test_list_doclibs_calls_doclibs_endpoint_and_extracts_drive_id() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path, request.url.query))
        return httpx.Response(
            200,
            json={
                "code": 0,
                "msg": "ok",
                "data": {
                    "items": [
                        {
                            "drive": {"id": "drive-1", "name": "Finance"},
                            "group": {"id": "group-1", "name": "Finance Group"},
                        },
                        {
                            "drive": {"id": "drive-2", "name": "HR"},
                            "group": {"id": "group-2", "name": "HR Group"},
                        },
                    ]
                },
            },
        )

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    doclibs = client.list_doclibs()

    assert requests == [("GET", "/v7/doclibs", b"page_num=1&page_size=100")]
    assert doclibs == [
        {"name": "Finance", "drive_id": "drive-1", "group_id": "group-1"},
        {"name": "HR", "drive_id": "drive-2", "group_id": "group-2"},
    ]


def test_get_current_service_principal_calls_expected_endpoint() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(
            (
                request.method,
                request.url.path,
                request.headers.get("Content-Type"),
            )
        )
        return httpx.Response(
            200,
            json={
                "code": 0,
                "msg": "ok",
                "data": {"id": "sp-1", "app_id": "app-1"},
            },
        )

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    principal = client.get_current_service_principal()

    assert principal == {"id": "sp-1", "app_id": "app-1"}
    assert requests == [("GET", "/v7/service_principals/current", "application/json")]


def test_open_drive_link_posts_expected_payload() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path, request.read()))
        return httpx.Response(200, json={"code": 0, "msg": "ok"})

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    client.open_drive_link(
        drive_id="drive-1",
        role_id="manageable",
        scope="company",
        opts={"allow_perm_apply": True},
    )

    assert requests == [
        (
            "POST",
            "/v7/drives/drive-1/open_link",
            b'{"opts":{"allow_perm_apply":true},"role_id":"manageable","scope":"company"}',
        )
    ]


def test_batch_create_drive_permissions_posts_expected_payload() -> None:
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path, request.read()))
        return httpx.Response(200, json={"code": 0, "msg": "ok"})

    client = WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=StubTokenProvider(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    client.batch_create_drive_permissions(
        drive_id="drive-1",
        role_id="manageable",
        subjects=[
            {
                "subject_id": "sp-1",
                "subject_type": "service_principal",
                "member_tag": "app",
            }
        ],
        overwrite=True,
    )

    assert requests == [
        (
            "POST",
            "/v7/drives/drive-1/permissions/batch_create",
            (
                b'{"overwrite":true,"role_id":"manageable","subjects":'
                b'[{"subject_id":"sp-1","subject_type":"service_principal","member_tag":"app"}]}'
            ),
        )
    ]
