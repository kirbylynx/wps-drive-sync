"""Configuration loading for the sync service."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import tomllib


def _normalize_remote_path(value: str) -> str:
    return value.strip().strip("/")


def _resolve_path(base_dir: Path, value: str) -> str:
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str((base_dir / path).resolve())


def _normalize_auth_mode(value: str) -> str:
    mode = value.strip().lower()
    if not mode:
        return "user"
    if mode not in {"user", "app"}:
        raise ValueError(f"unsupported sync auth_mode: {value}")
    return mode


def _normalize_watch_log_level(value: str) -> str:
    level = value.strip().lower()
    if not level:
        return "standard"
    if level not in {"quiet", "summary", "standard", "verbose"}:
        raise ValueError(f"unsupported watch log_level: {value}")
    return level


@dataclass(slots=True)
class AuthConfig:
    app_id: str
    app_key: str
    enable_kso_sign: bool = False
    redirect_host: str = "127.0.0.1"
    redirect_port: int = 17935


@dataclass(slots=True)
class RemoteConfig:
    drive_id: str
    root_path: str
    doclib_name: str = ""


@dataclass(slots=True)
class SyncConfig:
    auth_mode: str = "user"
    delete_policy: str = "recycle_bin"
    conflict_policy: str = "keep_both"
    reconcile_interval: int = 300
    hash_algo: str = "sha256"
    state_db_path: str = ".wps-drive-sync/state.db"


@dataclass(slots=True)
class WatchConfig:
    paths: list[str]
    recursive: bool = True
    debounce_seconds: float = 2.0
    log_level: str = "standard"


@dataclass(slots=True)
class AppConfig:
    auth: AuthConfig
    remote: RemoteConfig
    sync: SyncConfig
    watch: WatchConfig


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    base_dir = config_path.resolve().parent
    raw = tomllib.loads(config_path.read_text(encoding="utf-8"))

    auth = raw["auth"]
    remote = raw["remote"]
    sync = raw["sync"]
    watch = raw["watch"]

    return AppConfig(
        auth=AuthConfig(
            app_id=auth["app_id"],
            app_key=auth["app_key"],
            enable_kso_sign=bool(auth.get("enable_kso_sign", False)),
            redirect_host=str(auth.get("redirect_host", "127.0.0.1")),
            redirect_port=int(auth.get("redirect_port", 17935)),
        ),
        remote=RemoteConfig(
            drive_id=remote["drive_id"],
            root_path=_normalize_remote_path(remote["root_path"]),
            doclib_name=remote.get("doclib_name", ""),
        ),
        sync=SyncConfig(
            auth_mode=_normalize_auth_mode(sync.get("auth_mode", "user")),
            delete_policy=sync.get("delete_policy", "recycle_bin"),
            conflict_policy=sync.get("conflict_policy", "keep_both"),
            reconcile_interval=int(sync.get("reconcile_interval", 300)),
            hash_algo=sync.get("hash_algo", "sha256"),
            state_db_path=_resolve_path(
                base_dir,
                sync.get("state_db_path", ".wps-drive-sync/state.db"),
            ),
        ),
        watch=WatchConfig(
            paths=[_resolve_path(base_dir, entry) for entry in watch.get("paths", [])],
            recursive=bool(watch.get("recursive", True)),
            debounce_seconds=float(watch.get("debounce_seconds", 2.0)),
            log_level=_normalize_watch_log_level(watch.get("log_level", "standard")),
        ),
    )


def update_remote_config(
    path: str | Path,
    *,
    drive_id: str,
    doclib_name: str | None = None,
) -> None:
    config_path = Path(path)
    raw = tomllib.loads(config_path.read_text(encoding="utf-8"))
    remote = dict(raw.get("remote", {}))
    remote["drive_id"] = drive_id
    if doclib_name is not None:
        remote["doclib_name"] = doclib_name
    raw["remote"] = remote
    config_path.write_text(_dump_toml(raw), encoding="utf-8")


def _dump_toml(data: dict[str, Any]) -> str:
    lines: list[str] = []
    for section, values in data.items():
        if not isinstance(values, dict):
            continue
        lines.append(f"[{section}]")
        for key, value in values.items():
            lines.append(f"{key} = {_toml_literal(value)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _toml_literal(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_literal(item) for item in value) + "]"
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'
