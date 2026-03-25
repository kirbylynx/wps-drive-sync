"""CLI entrypoint."""

from __future__ import annotations

import argparse
from datetime import datetime
from dataclasses import dataclass
from dataclasses import replace
from pathlib import Path
from typing import Sequence

import httpx
from watchdog.observers import Observer

from wps_drive_sync.auth_store import AuthStore
from wps_drive_sync.auth import KsoSigner, TokenProvider, UserTokenProvider
from wps_drive_sync.bootstrap import bootstrap_remote_tree
from wps_drive_sync.client import WpsClient
from wps_drive_sync.config import AppConfig, RemoteConfig, load_config, update_remote_config
from wps_drive_sync.drive_grant_service import DriveGrantService
from wps_drive_sync.resolver import (
    DoclibAmbiguousError,
    DoclibNotFoundError,
    MissingDriveConfigurationError,
    resolve_drive,
)
from wps_drive_sync.state import StateStore
from wps_drive_sync.sync_engine import sync_once
from wps_drive_sync.user_auth_service import UserAuthService
from wps_drive_sync.watch_service import WatchService, run_watch_loop


@dataclass(slots=True)
class DoctorCheck:
    level: str
    name: str
    detail: str


@dataclass(slots=True)
class WatchLogger:
    level: str

    def _print(self, message: str) -> None:
        timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        print(f"{timestamp} {message}")

    def log_recorded(self, relative_path: str) -> None:
        if self.level != "verbose":
            return
        self._print(f"watch event:\t{relative_path}")

    def log_trigger(self, reason: str, paths: list[str]) -> None:
        if self.level != "verbose":
            return
        if paths:
            self._print(f"watch trigger:\treason={reason}\tpaths={', '.join(paths)}")
            return
        self._print(f"watch trigger:\treason={reason}")

    def log_result(self, reason: str, paths: list[str], result: SyncRunResult) -> None:
        if self.level == "quiet":
            return
        self._print(
            "watch sync:"
            f"\treason={reason}"
            f"\tcreated={result.created}"
            f"\tupdated={result.updated}"
            f"\trecycled={result.recycled}"
            f"\tconflicted={result.conflicted}"
            f"\tskipped={result.skipped}"
        )
        if self.level in {"standard", "verbose"} and paths:
            self._print(f"watch paths:\t{', '.join(paths)}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wps-drive-sync")
    subparsers = parser.add_subparsers(dest="command", required=True)

    bootstrap_parser = subparsers.add_parser("bootstrap")
    bootstrap_parser.add_argument("--config", required=True)

    once_parser = subparsers.add_parser("once")
    once_parser.add_argument("--config", required=True)

    watch_parser = subparsers.add_parser("watch")
    watch_parser.add_argument("--config", required=True)

    doctor_parser = subparsers.add_parser("doctor")
    doctor_parser.add_argument("--config", required=True)

    sync_parser = subparsers.add_parser("sync")
    sync_subparsers = sync_parser.add_subparsers(dest="sync_command", required=True)

    sync_status_parser = sync_subparsers.add_parser("status")
    sync_status_parser.add_argument("--config", required=True)

    auth_parser = subparsers.add_parser("auth")
    auth_subparsers = auth_parser.add_subparsers(dest="auth_command", required=True)

    auth_login_parser = auth_subparsers.add_parser("login")
    auth_login_parser.add_argument("--config", required=True)

    auth_status_parser = auth_subparsers.add_parser("status")
    auth_status_parser.add_argument("--config", required=True)

    auth_logout_parser = auth_subparsers.add_parser("logout")
    auth_logout_parser.add_argument("--config", required=True)

    doclibs_parser = subparsers.add_parser("doclibs")
    doclibs_subparsers = doclibs_parser.add_subparsers(dest="doclibs_command", required=True)

    doclibs_list_parser = doclibs_subparsers.add_parser("list")
    doclibs_list_parser.add_argument("--config", required=True)

    doclibs_resolve_parser = doclibs_subparsers.add_parser("resolve")
    doclibs_resolve_parser.add_argument("--config", required=True)
    doclibs_resolve_parser.add_argument("--name", default="")
    doclibs_resolve_parser.add_argument("--write-config", action="store_true")

    doclibs_bind_parser = doclibs_subparsers.add_parser("bind")
    doclibs_bind_parser.add_argument("--config", required=True)

    drive_parser = subparsers.add_parser("drive")
    drive_subparsers = drive_parser.add_subparsers(dest="drive_command", required=True)

    drive_grant_parser = drive_subparsers.add_parser("grant")
    drive_grant_parser.add_argument("--config", required=True)

    drive_status_parser = drive_subparsers.add_parser("status")
    drive_status_parser.add_argument("--config", required=True)

    recycle_parser = subparsers.add_parser("recycle")
    recycle_subparsers = recycle_parser.add_subparsers(dest="recycle_command", required=True)

    recycle_list_parser = recycle_subparsers.add_parser("list")
    recycle_list_parser.add_argument("--config", required=True)

    recycle_restore_parser = recycle_subparsers.add_parser("restore")
    recycle_restore_parser.add_argument("--config", required=True)
    recycle_restore_parser.add_argument("file_id")

    recycle_purge_parser = recycle_subparsers.add_parser("purge")
    recycle_purge_parser.add_argument("--config", required=True)
    recycle_purge_parser.add_argument("--target", required=True, choices=["second", "permanent"])
    recycle_purge_parser.add_argument("file_ids", nargs="+")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    config_path = Path(args.config)
    config = load_config(config_path)

    if args.command == "bootstrap":
        return bootstrap_command(config)
    if args.command == "once":
        return once_command(config)
    if args.command == "watch":
        return watch_command(config)
    if args.command == "doctor":
        return doctor_command(config)
    if args.command == "sync" and args.sync_command == "status":
        return sync_status_command(config)
    if args.command == "auth" and args.auth_command == "login":
        return auth_login_command(config)
    if args.command == "auth" and args.auth_command == "status":
        return auth_status_command(config)
    if args.command == "auth" and args.auth_command == "logout":
        return auth_logout_command(config)
    if args.command == "doclibs" and args.doclibs_command == "list":
        return doclibs_list_command(config)
    if args.command == "doclibs" and args.doclibs_command == "resolve":
        return doclibs_resolve_command(
            config=config,
            config_path=config_path,
            name=args.name,
            write_config=bool(args.write_config),
        )
    if args.command == "doclibs" and args.doclibs_command == "bind":
        return doclibs_bind_command(config=config, config_path=config_path)
    if args.command == "drive" and args.drive_command == "grant":
        return drive_grant_command(config)
    if args.command == "drive" and args.drive_command == "status":
        return drive_status_command(config)
    if args.command == "recycle" and args.recycle_command == "list":
        return recycle_list_command(config)
    if args.command == "recycle" and args.recycle_command == "restore":
        return recycle_restore_command(config, args.file_id)
    if args.command == "recycle" and args.recycle_command == "purge":
        return recycle_purge_command(config, args.file_ids, args.target)
    return 1


def bootstrap_command(config: AppConfig) -> int:
    client = _build_runtime_client(config)
    resolved_config = _resolve_runtime_config(config, client)
    if resolved_config is None:
        return 1
    if not _ensure_runtime_ready(resolved_config):
        return 1
    result = bootstrap_remote_tree(resolved_config, client)
    print(
        "bootstrap complete:"
        f" root={result['root']['name']}"
        f" conflicts={result['conflicts']['name']}"
    )
    return 0


def once_command(config: AppConfig) -> int:
    client = _build_runtime_client(config)
    resolved_config = _resolve_runtime_config(config, client)
    if resolved_config is None:
        return 1
    if not _ensure_runtime_ready(resolved_config):
        return 1
    store = _build_state_store(resolved_config)
    try:
        result = sync_once(resolved_config, client, store)
    except ValueError as exc:
        print(f"sync failed: {exc}")
        return 1
    print(
        "sync complete:"
        f" created={result.created}"
        f" updated={result.updated}"
        f" recycled={result.recycled}"
        f" conflicted={result.conflicted}"
        f" skipped={result.skipped}"
    )
    return 0


def watch_command(config: AppConfig) -> int:
    client = _build_runtime_client(config)
    resolved_config = _resolve_runtime_config(config, client)
    if resolved_config is None:
        return 1
    if not _ensure_runtime_ready(resolved_config):
        return 1
    store = _build_state_store(resolved_config)
    watch_logger = WatchLogger(level=resolved_config.watch.log_level)
    try:
        startup_result = sync_once(resolved_config, client, store)
    except ValueError as exc:
        print(f"watch failed: {exc}")
        return 1
    watch_logger.log_result("startup", [], startup_result)
    service = WatchService(
        debounce_seconds=resolved_config.watch.debounce_seconds,
        reconcile_interval=float(resolved_config.sync.reconcile_interval),
        on_recorded=watch_logger.log_recorded if resolved_config.watch.log_level == "verbose" else None,
    )

    def _watch_sync_callback(reason: str, paths: list[str]) -> None:
        watch_logger.log_trigger(reason, paths)
        result = sync_once(resolved_config, client, store)
        watch_logger.log_result(reason, paths, result)

    run_watch_loop(
        watch_paths=resolved_config.watch.paths,
        recursive=resolved_config.watch.recursive,
        service=service,
        sync_callback=_watch_sync_callback,
        observer=Observer(),
    )
    return 0


def doctor_command(config: AppConfig) -> int:
    checks = [
        DoctorCheck("OK", "config", f"state_db={config.sync.state_db_path}"),
        DoctorCheck("OK", "auth_mode", config.sync.auth_mode),
        _doctor_check_watch_paths(config),
    ]
    auth_store = _build_auth_store(config)

    if config.sync.auth_mode == "user":
        user_session = auth_store.load_user_session()
        if user_session is None:
            checks.append(DoctorCheck("FAIL", "user_session", "run `auth login` first"))
            checks.append(DoctorCheck("WARN", "doclibs_access", "skipped: user login required"))
        else:
            checks.append(
                DoctorCheck(
                    "OK",
                    "user_session",
                    f"token_type={user_session.token_type} expires_at={user_session.expires_at}",
                )
            )
            checks.append(_doctor_check_doclibs_access(config))
    else:
        drive_grant = auth_store.load_drive_grant(config.remote.drive_id.strip())
        if config.remote.drive_id.strip() and drive_grant is not None:
            checks.append(
                DoctorCheck(
                    "OK",
                    "drive_grant",
                    f"subject_id={drive_grant.subject_id} role_id={drive_grant.role_id}",
                )
            )
        else:
            checks.append(
                DoctorCheck(
                    "WARN",
                    "drive_grant",
                    "not verified: run `drive status` or switch to user mode",
                )
            )
        checks.append(DoctorCheck("WARN", "doclibs_access", "skipped: app mode does not prove user-visible doclibs"))

    drive_id = config.remote.drive_id.strip()
    if drive_id:
        checks.append(DoctorCheck("OK", "drive_id", drive_id))
    else:
        checks.append(
            DoctorCheck(
                "FAIL",
                "drive_id",
                "missing target drive: run `doclibs bind` or `doclibs resolve --write-config`",
            )
        )

    checks.append(
        DoctorCheck(
            "WARN",
            "recycle",
            "scope/resource model not auto-verified; test with `recycle list` if needed",
        )
    )

    for check in checks:
        print(f"{check.level}\t{check.name}\t{check.detail}")

    ok_count = sum(1 for check in checks if check.level == "OK")
    warn_count = sum(1 for check in checks if check.level == "WARN")
    fail_count = sum(1 for check in checks if check.level == "FAIL")
    print(f"doctor summary: ok={ok_count} warn={warn_count} fail={fail_count}")
    return 0 if fail_count == 0 else 1


def sync_status_command(config: AppConfig) -> int:
    store = _build_state_store(config)
    records = list(store.list_all().values())
    counts: dict[str, int] = {}
    for record in records:
        counts[record.status] = counts.get(record.status, 0) + 1

    latest_sync_at = max((record.last_sync_at for record in records), default=None)

    print(f"auth_mode\t{config.sync.auth_mode}")
    print(f"drive_id\t{config.remote.drive_id or 'n/a'}")
    print(f"root_path\t{config.remote.root_path}")
    print(f"watch_paths\t{len(config.watch.paths)}")
    print(f"records\t{len(records)}")
    for status in sorted(counts):
        print(f"status.{status}\t{counts[status]}")
    print(f"last_sync_at\t{latest_sync_at if latest_sync_at is not None else 'n/a'}")
    return 0


def auth_login_command(config: AppConfig) -> int:
    service = _build_user_auth_service(config)
    session = service.login(
        scopes=[
            "kso.drive.readwrite",
            "kso.file.readwrite",
            "kso.file_permission.readwrite",
            "kso.doclib.read",
        ],
        state="wps-drive-sync",
    )
    print(
        "login complete:"
        f" token_type={session.token_type}"
        f" expires_at={session.expires_at}"
    )
    return 0


def auth_status_command(config: AppConfig) -> int:
    store = _build_auth_store(config)
    session = store.load_user_session()
    if session is None:
        print("not logged in")
        return 1
    print(
        "logged in:"
        f" token_type={session.token_type}"
        f" expires_at={session.expires_at}"
    )
    return 0


def auth_logout_command(config: AppConfig) -> int:
    store = _build_auth_store(config)
    store.delete_user_session()
    print("logged out")
    return 0


def recycle_list_command(config: AppConfig) -> int:
    client = _build_client(config)
    try:
        deleted_files = client.list_deleted_files(config.remote.drive_id)
    except httpx.HTTPStatusError as exc:
        print(f"recycle list failed: {_describe_http_error(exc)}")
        return 1
    if not deleted_files:
        print("recycle bin is empty")
        return 0
    for item in deleted_files:
        print(f"{item.get('id', '')}\t{item.get('name', '')}")
    return 0


def recycle_restore_command(config: AppConfig, file_id: str) -> int:
    client = _build_client(config)
    try:
        client.restore_deleted_file(file_id)
    except httpx.HTTPStatusError as exc:
        print(f"recycle restore failed: {_describe_http_error(exc)}")
        return 1
    print(f"restored {file_id}")
    return 0


def recycle_purge_command(config: AppConfig, file_ids: list[str], target: str) -> int:
    client = _build_client(config)
    try:
        client.batch_delete_deleted_files(file_ids, delete_type=target)
    except httpx.HTTPStatusError as exc:
        print(f"recycle purge failed: {_describe_http_error(exc)}")
        return 1
    print(f"purged {len(file_ids)} file(s) to {target}")
    return 0


def doclibs_list_command(config: AppConfig) -> int:
    try:
        client = _build_user_client(config)
    except RuntimeError:
        print("not logged in: run `auth login` first")
        return 1
    doclibs = client.list_doclibs()
    if not doclibs:
        print("no doclibs found")
        return 0
    for index, item in enumerate(doclibs, start=1):
        print(f"{index}\t{item.get('name', '')}\t{item.get('drive_id', '')}")
    return 0


def doclibs_resolve_command(
    *,
    config: AppConfig,
    config_path: Path,
    name: str,
    write_config: bool,
) -> int:
    try:
        client = _build_user_client(config)
    except RuntimeError:
        print("resolve failed: run `auth login` first")
        return 1
    doclib_name = name.strip() or config.remote.doclib_name
    try:
        resolved = resolve_drive(
            drive_id="",
            doclib_name=doclib_name,
            list_doclibs=client.list_doclibs,
        )
    except (DoclibNotFoundError, DoclibAmbiguousError, MissingDriveConfigurationError) as exc:
        print(f"resolve failed: {exc}")
        return 1

    print(f"resolved doclib '{resolved.doclib_name}' -> drive_id={resolved.drive_id}")
    if write_config:
        update_remote_config(
            config_path,
            drive_id=resolved.drive_id,
            doclib_name=resolved.doclib_name,
        )
        print(f"config updated: remote.drive_id={resolved.drive_id}")
    return 0


def doclibs_bind_command(*, config: AppConfig, config_path: Path) -> int:
    try:
        client = _build_user_client(config)
    except RuntimeError:
        print("not logged in: run `auth login` first")
        return 1
    doclibs = client.list_doclibs()
    if not doclibs:
        print("no doclibs found")
        return 1

    for index, item in enumerate(doclibs, start=1):
        print(f"{index}\t{item.get('name', '')}\t{item.get('drive_id', '')}")

    selected = input("select doclib index: ").strip()
    if not selected.isdigit():
        print("invalid selection: expected a number")
        return 1

    selected_index = int(selected)
    if selected_index < 1 or selected_index > len(doclibs):
        print("invalid selection: out of range")
        return 1

    chosen = doclibs[selected_index - 1]
    drive_id = str(chosen.get("drive_id", "")).strip()
    if not drive_id:
        print("selected doclib has no drive_id")
        return 1

    doclib_name = str(chosen.get("name", "")).strip()
    update_remote_config(
        config_path,
        drive_id=drive_id,
        doclib_name=doclib_name if doclib_name else None,
    )
    print(f"bound doclib '{doclib_name}' -> drive_id={drive_id}")
    return 0


def drive_grant_command(config: AppConfig) -> int:
    drive_id = config.remote.drive_id.strip()
    if not drive_id:
        print("missing target drive: configure remote.drive_id before `drive grant`")
        return 1

    service = _build_drive_grant_service(config)
    grant = service.grant_drive(
        drive_id=drive_id,
        role_id="manageable",
        subject_type="service_principal",
        member_tag="app",
        scope="company",
        overwrite=True,
    )
    print(
        "drive grant complete:"
        f" drive_id={grant.drive_id}"
        f" subject_id={grant.subject_id}"
        f" role_id={grant.role_id}"
    )
    return 0


def drive_status_command(config: AppConfig) -> int:
    drive_id = config.remote.drive_id.strip()
    if not drive_id:
        print("missing target drive: configure remote.drive_id before `drive status`")
        return 1

    store = _build_auth_store(config)
    grant = store.load_drive_grant(drive_id)
    if grant is None:
        print(f"drive grant missing: drive_id={drive_id}")
        return 1

    print(
        "drive grant status:"
        f" drive_id={grant.drive_id}"
        f" subject_id={grant.subject_id}"
        f" role_id={grant.role_id}"
        f" granted_at={grant.granted_at}"
    )
    return 0


def _build_client(config: AppConfig) -> WpsClient:
    token_provider = TokenProvider(app_id=config.auth.app_id, app_key=config.auth.app_key)
    signer = None
    if config.auth.enable_kso_sign:
        signer = KsoSigner(
            access_key=config.auth.app_id,
            secret_key=config.auth.app_key,
        )
    return WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=token_provider,
        http_client=httpx.Client(base_url="https://openapi.wps.cn"),
        signer=signer,
    )


def _build_user_client(config: AppConfig) -> WpsClient:
    token_provider = UserTokenProvider(
        app_id=config.auth.app_id,
        app_key=config.auth.app_key,
        store=_build_auth_store(config),
    )
    signer = None
    if config.auth.enable_kso_sign:
        signer = KsoSigner(
            access_key=config.auth.app_id,
            secret_key=config.auth.app_key,
        )
    return WpsClient(
        base_url="https://openapi.wps.cn",
        token_provider=token_provider,
        http_client=httpx.Client(base_url="https://openapi.wps.cn"),
        signer=signer,
    )


def _build_runtime_client(config: AppConfig) -> WpsClient:
    if config.sync.auth_mode == "user":
        return _build_user_client(config)
    return _build_client(config)


def _build_state_store(config: AppConfig) -> StateStore:
    return StateStore(config.sync.state_db_path)


def _build_auth_store(config: AppConfig) -> AuthStore:
    return AuthStore(config.sync.state_db_path)


def _build_drive_grant_service(config: AppConfig) -> DriveGrantService:
    return DriveGrantService(
        client=_build_client(config),
        store=_build_auth_store(config),
    )


def _build_user_auth_service(config: AppConfig) -> UserAuthService:
    return UserAuthService(
        app_id=config.auth.app_id,
        app_key=config.auth.app_key,
        redirect_host=config.auth.redirect_host,
        redirect_port=config.auth.redirect_port,
        store=_build_auth_store(config),
        client=httpx.Client(base_url="https://openapi.wps.cn"),
    )


def _ensure_drive_granted(config: AppConfig) -> bool:
    drive_id = config.remote.drive_id.strip()
    if not drive_id:
        print("missing target drive: configure remote.drive_id before running sync")
        return False

    store = _build_auth_store(config)
    if store.load_drive_grant(drive_id) is not None:
        return True

    print(f"drive grant missing: run `drive grant` first for drive_id={drive_id}")
    return False


def _ensure_user_runtime_ready(config: AppConfig) -> bool:
    store = _build_auth_store(config)
    if store.load_user_session() is not None:
        return True
    print("not logged in: run `auth login` first")
    return False


def _ensure_runtime_ready(config: AppConfig) -> bool:
    if config.sync.auth_mode == "user":
        return _ensure_user_runtime_ready(config)
    return _ensure_drive_granted(config)


def _doctor_check_watch_paths(config: AppConfig) -> DoctorCheck:
    if not config.watch.paths:
        return DoctorCheck("FAIL", "watch_paths", "no watch paths configured")

    missing = [watch_path for watch_path in config.watch.paths if not Path(watch_path).exists()]
    if missing:
        return DoctorCheck("FAIL", "watch_paths", f"missing path: {missing[0]}")

    if len(config.watch.paths) > 1:
        names: set[str] = set()
        for watch_path in config.watch.paths:
            name = Path(watch_path).name.strip()
            if not name:
                return DoctorCheck("FAIL", "watch_paths", f"invalid watch root path: {watch_path}")
            if name in names:
                return DoctorCheck("FAIL", "watch_paths", f"duplicate watch root name: {name}")
            names.add(name)

    return DoctorCheck("OK", "watch_paths", f"{len(config.watch.paths)} path(s) ready")


def _doctor_check_doclibs_access(config: AppConfig) -> DoctorCheck:
    try:
        client = _build_user_client(config)
        doclibs = client.list_doclibs()
    except RuntimeError:
        return DoctorCheck("WARN", "doclibs_access", "skipped: user login required")
    except httpx.HTTPStatusError as exc:
        return DoctorCheck("FAIL", "doclibs_access", _describe_http_error(exc))

    return DoctorCheck("OK", "doclibs_access", f"{len(doclibs)} doclib(s) visible")


def _describe_http_error(exc: httpx.HTTPStatusError) -> str:
    response = exc.response
    body = response.text.strip()
    if body:
        return f"{response.status_code} {body}"
    return str(response.status_code)


def _resolve_runtime_config(config: AppConfig, client: WpsClient) -> AppConfig | None:
    try:
        resolved = resolve_drive(
            drive_id=config.remote.drive_id,
            doclib_name=config.remote.doclib_name,
            list_doclibs=client.list_doclibs,
        )
    except MissingDriveConfigurationError:
        print(
            "missing target drive: configure remote.drive_id "
            "or use `doclibs bind` / `doclibs resolve` first"
        )
        return None
    except DoclibNotFoundError as exc:
        print(f"{exc} run `doclibs list` to inspect available doclibs")
        return None
    except DoclibAmbiguousError as exc:
        print(f"{exc} run `doclibs bind` to choose one explicitly")
        return None

    if (
        resolved.drive_id == config.remote.drive_id
        and (not resolved.doclib_name or resolved.doclib_name == config.remote.doclib_name)
    ):
        return config

    return replace(
        config,
        remote=RemoteConfig(
            drive_id=resolved.drive_id,
            root_path=config.remote.root_path,
            doclib_name=resolved.doclib_name or config.remote.doclib_name,
        ),
    )
