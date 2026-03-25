import tomllib
from pathlib import Path

from wps_drive_sync.config import AppConfig, load_config, update_remote_config


def test_load_config_from_toml(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        """
[auth]
app_id = "app-id"
app_key = "secret"
enable_kso_sign = true
redirect_host = "127.0.0.1"
redirect_port = 17935

[remote]
drive_id = "drive-1"
doclib_name = "Finance"
root_path = "/team/docs"

[sync]
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 120
hash_algo = "sha256"
state_db_path = "state/sync.db"

[watch]
paths = ["C:/docs", "D:/docs"]
recursive = true
debounce_seconds = 2.5
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert isinstance(config, AppConfig)
    assert config.auth.app_id == "app-id"
    assert config.auth.enable_kso_sign is True
    assert config.auth.redirect_host == "127.0.0.1"
    assert config.auth.redirect_port == 17935
    assert config.remote.drive_id == "drive-1"
    assert config.remote.doclib_name == "Finance"
    assert config.remote.root_path == "team/docs"
    assert config.sync.delete_policy == "recycle_bin"
    assert config.sync.auth_mode == "user"
    assert config.sync.state_db_path == str((tmp_path / "state" / "sync.db").resolve())
    assert config.watch.paths == [str(Path("C:/docs")), str(Path("D:/docs"))]
    assert config.watch.debounce_seconds == 2.5
    assert config.watch.log_level == "standard"


def test_load_config_resolves_relative_paths_against_config_file(tmp_path: Path) -> None:
    config_dir = tmp_path / "conf"
    config_dir.mkdir()
    (config_dir / "watch").mkdir()
    config_path = config_dir / "config.toml"
    config_path.write_text(
        """
[auth]
app_id = "app-id"
app_key = "secret"
enable_kso_sign = false
redirect_host = "127.0.0.1"
redirect_port = 17935

[remote]
drive_id = "drive-1"
doclib_name = "Finance"
root_path = "/team/docs"

[sync]
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 120
hash_algo = "sha256"
state_db_path = "state/sync.db"

[watch]
paths = ["watch"]
recursive = true
debounce_seconds = 2.5
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.sync.state_db_path == str(config_dir / "state" / "sync.db")
    assert config.watch.paths == [str(config_dir / "watch")]


def test_update_remote_config_writes_drive_id_and_doclib_name(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        """
[auth]
app_id = "app-id"
app_key = "secret"
enable_kso_sign = false
redirect_host = "127.0.0.1"
redirect_port = 17935

[remote]
drive_id = ""
doclib_name = ""
root_path = "/team/docs"

[sync]
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 120
hash_algo = "sha256"
state_db_path = "state/sync.db"

[watch]
paths = ["watch"]
recursive = true
debounce_seconds = 2.5
""".strip(),
        encoding="utf-8",
    )

    update_remote_config(config_path, drive_id="drive-2", doclib_name="HR")

    data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    assert data["remote"]["drive_id"] == "drive-2"
    assert data["remote"]["doclib_name"] == "HR"
    assert data["remote"]["root_path"] == "/team/docs"


def test_load_config_uses_default_auth_redirect_settings(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        """
[auth]
app_id = "app-id"
app_key = "secret"
enable_kso_sign = false

[remote]
drive_id = "drive-1"
doclib_name = ""
root_path = "/team/docs"

[sync]
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 120
hash_algo = "sha256"
state_db_path = "state/sync.db"

[watch]
paths = ["watch"]
recursive = true
debounce_seconds = 2.5
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.auth.redirect_host == "127.0.0.1"
    assert config.auth.redirect_port == 17935
    assert config.sync.auth_mode == "user"


def test_load_config_supports_sync_auth_mode_app(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        """
[auth]
app_id = "app-id"
app_key = "secret"
enable_kso_sign = false

[remote]
drive_id = "drive-1"
doclib_name = ""
root_path = "/team/docs"

[sync]
auth_mode = "app"
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 120
hash_algo = "sha256"
state_db_path = "state/sync.db"

[watch]
paths = ["watch"]
recursive = true
debounce_seconds = 2.5
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.sync.auth_mode == "app"


def test_load_config_supports_watch_log_level_verbose(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        """
[auth]
app_id = "app-id"
app_key = "secret"
enable_kso_sign = false

[remote]
drive_id = "drive-1"
doclib_name = ""
root_path = "/team/docs"

[sync]
auth_mode = "user"
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 120
hash_algo = "sha256"
state_db_path = "state/sync.db"

[watch]
paths = ["watch"]
recursive = true
debounce_seconds = 2.5
log_level = "verbose"
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.watch.log_level == "verbose"


def test_load_config_uses_wps_drive_sync_default_state_db_path(tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        """
[auth]
app_id = "app-id"
app_key = "secret"
enable_kso_sign = false

[remote]
drive_id = "drive-1"
doclib_name = ""
root_path = "/team/docs"

[sync]
auth_mode = "user"
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 120
hash_algo = "sha256"

[watch]
paths = ["watch"]
recursive = true
debounce_seconds = 2.5
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.sync.state_db_path == str((tmp_path / ".wps-drive-sync" / "state.db").resolve())
