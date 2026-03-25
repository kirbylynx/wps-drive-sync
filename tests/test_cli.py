import re
from pathlib import Path

import httpx

from wps_drive_sync import cli
from wps_drive_sync.auth import KsoSigner
from wps_drive_sync.config import (
    AppConfig,
    AuthConfig,
    RemoteConfig,
    SyncConfig,
    WatchConfig,
)
from wps_drive_sync.sync_engine import SyncRunResult


WATCH_LOG_PREFIX_PATTERN = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}"


def test_cli_bootstrap_dispatches_to_bootstrap_command(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    calls: list[tuple[str, str]] = []

    monkeypatch.setattr(cli, "load_config", lambda path: {"config_path": str(path)})
    monkeypatch.setattr(
        cli,
        "bootstrap_command",
        lambda config: calls.append(("bootstrap", config["config_path"])) or 0,
    )

    exit_code = cli.main(["bootstrap", "--config", str(config_path)])

    assert exit_code == 0
    assert calls == [("bootstrap", str(config_path))]


def test_cli_recycle_restore_dispatches_with_file_id(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    calls: list[tuple[str, str]] = []

    monkeypatch.setattr(cli, "load_config", lambda path: {"config_path": str(path)})
    monkeypatch.setattr(
        cli,
        "recycle_restore_command",
        lambda config, file_id: calls.append((config["config_path"], file_id)) or 0,
    )

    exit_code = cli.main(["recycle", "restore", "--config", str(config_path), "file-1"])

    assert exit_code == 0
    assert calls == [(str(config_path), "file-1")]


def test_cli_doclibs_list_dispatches_to_command(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    calls: list[str] = []

    monkeypatch.setattr(cli, "load_config", lambda path: {"config_path": str(path)})
    monkeypatch.setattr(
        cli,
        "doclibs_list_command",
        lambda config: calls.append(config["config_path"]) or 0,
    )

    exit_code = cli.main(["doclibs", "list", "--config", str(config_path)])

    assert exit_code == 0
    assert calls == [str(config_path)]


def test_cli_auth_login_dispatches_to_command(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    calls: list[str] = []

    monkeypatch.setattr(cli, "load_config", lambda path: {"config_path": str(path)})
    monkeypatch.setattr(
        cli,
        "auth_login_command",
        lambda config: calls.append(config["config_path"]) or 0,
    )

    exit_code = cli.main(["auth", "login", "--config", str(config_path)])

    assert exit_code == 0
    assert calls == [str(config_path)]


def test_cli_drive_grant_dispatches_to_command(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    calls: list[str] = []

    monkeypatch.setattr(cli, "load_config", lambda path: {"config_path": str(path)})
    monkeypatch.setattr(
        cli,
        "drive_grant_command",
        lambda config: calls.append(config["config_path"]) or 0,
    )

    exit_code = cli.main(["drive", "grant", "--config", str(config_path)])

    assert exit_code == 0
    assert calls == [str(config_path)]


def test_cli_doctor_dispatches_to_command(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    calls: list[str] = []

    monkeypatch.setattr(cli, "load_config", lambda path: {"config_path": str(path)})
    monkeypatch.setattr(
        cli,
        "doctor_command",
        lambda config: calls.append(config["config_path"]) or 0,
    )

    exit_code = cli.main(["doctor", "--config", str(config_path)])

    assert exit_code == 0
    assert calls == [str(config_path)]


def test_cli_sync_status_dispatches_to_command(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    calls: list[str] = []

    monkeypatch.setattr(cli, "load_config", lambda path: {"config_path": str(path)})
    monkeypatch.setattr(
        cli,
        "sync_status_command",
        lambda config: calls.append(config["config_path"]) or 0,
    )

    exit_code = cli.main(["sync", "status", "--config", str(config_path)])

    assert exit_code == 0
    assert calls == [str(config_path)]


def test_build_parser_uses_wps_drive_sync_program_name() -> None:
    parser = cli.build_parser()

    assert parser.prog == "wps-drive-sync"


def test_watch_command_runs_initial_sync_and_starts_watch_loop(monkeypatch, tmp_path: Path) -> None:
    calls: list[object] = []
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(tmp_path)],
            recursive=True,
            debounce_seconds=1.0,
            log_level="quiet",
        ),
    )

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_build_state_store", lambda _config: "store")
    monkeypatch.setattr(cli, "_resolve_runtime_config", lambda cfg, _client: cfg)
    monkeypatch.setattr(cli, "_ensure_runtime_ready", lambda _config: True)
    monkeypatch.setattr(cli, "sync_once", lambda *args: calls.append(("sync_once", args)) or None)
    monkeypatch.setattr(
        cli,
        "run_watch_loop",
        lambda **kwargs: calls.append(("run_watch_loop", kwargs["watch_paths"], kwargs["recursive"])) or None,
    )
    monkeypatch.setattr(cli, "Observer", lambda: "observer")

    exit_code = cli.watch_command(config)

    assert exit_code == 0
    assert calls[0][0] == "sync_once"
    assert calls[1] == ("run_watch_loop", [str(tmp_path)], True)


def test_watch_command_prints_summary_logs_in_summary_mode(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(tmp_path)],
            recursive=True,
            debounce_seconds=1.0,
            log_level="summary",
        ),
    )
    results = iter(
        [
            SyncRunResult(created=1, updated=0, recycled=0, conflicted=0, skipped=0),
            SyncRunResult(created=0, updated=1, recycled=0, conflicted=0, skipped=0),
        ]
    )

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_build_state_store", lambda _config: "store")
    monkeypatch.setattr(cli, "_resolve_runtime_config", lambda cfg, _client: cfg)
    monkeypatch.setattr(cli, "_ensure_runtime_ready", lambda _config: True)
    monkeypatch.setattr(cli, "sync_once", lambda *_args: next(results))
    monkeypatch.setattr(
        cli,
        "run_watch_loop",
        lambda **kwargs: kwargs["sync_callback"]("events", ["report.docx"]),
    )
    monkeypatch.setattr(cli, "Observer", lambda: "observer")

    exit_code = cli.watch_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert re.search(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch sync:\treason=startup\tcreated=1\tupdated=0",
        output,
    )
    assert re.search(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch sync:\treason=events\tcreated=0\tupdated=1",
        output,
    )
    assert "watch paths:" not in output


def test_watch_command_prints_paths_in_standard_mode(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(tmp_path)],
            recursive=True,
            debounce_seconds=1.0,
            log_level="standard",
        ),
    )
    results = iter(
        [
            SyncRunResult(created=0, updated=0, recycled=0, conflicted=0, skipped=1),
            SyncRunResult(created=0, updated=1, recycled=0, conflicted=0, skipped=0),
        ]
    )

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_build_state_store", lambda _config: "store")
    monkeypatch.setattr(cli, "_resolve_runtime_config", lambda cfg, _client: cfg)
    monkeypatch.setattr(cli, "_ensure_runtime_ready", lambda _config: True)
    monkeypatch.setattr(cli, "sync_once", lambda *_args: next(results))
    monkeypatch.setattr(
        cli,
        "run_watch_loop",
        lambda **kwargs: kwargs["sync_callback"]("events", ["alpha/report.docx", "beta/report.docx"]),
    )
    monkeypatch.setattr(cli, "Observer", lambda: "observer")

    exit_code = cli.watch_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert re.search(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch sync:\treason=events\tcreated=0\tupdated=1",
        output,
    )
    assert re.search(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch paths:\talpha/report.docx, beta/report.docx",
        output,
    )


def test_watch_logger_prints_verbose_lines_with_timestamp(capsys) -> None:
    logger = cli.WatchLogger(level="verbose")

    logger.log_recorded("alpha/report.docx")
    logger.log_trigger("events", ["alpha/report.docx"])
    logger.log_result(
        "events",
        ["alpha/report.docx"],
        SyncRunResult(created=1, updated=0, recycled=0, conflicted=0, skipped=0),
    )

    output_lines = [line for line in capsys.readouterr().out.splitlines() if line]
    assert re.fullmatch(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch event:\talpha/report.docx",
        output_lines[0],
    )
    assert re.fullmatch(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch trigger:\treason=events\tpaths=alpha/report.docx",
        output_lines[1],
    )
    assert re.fullmatch(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch sync:\treason=events\tcreated=1\tupdated=0\trecycled=0\tconflicted=0\tskipped=0",
        output_lines[2],
    )
    assert re.fullmatch(
        rf"{WATCH_LOG_PREFIX_PATTERN} watch paths:\talpha/report.docx",
        output_lines[3],
    )


def test_build_client_enables_kso_signer_when_config_requests_it(tmp_path: Path) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=True),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    client = cli._build_client(config)

    assert isinstance(client._signer, KsoSigner)


def test_doctor_command_reports_user_mode_ready(monkeypatch, tmp_path: Path, capsys) -> None:
    watch_alpha = tmp_path / "alpha"
    watch_beta = tmp_path / "beta"
    watch_alpha.mkdir()
    watch_beta.mkdir()
    config = AppConfig(
        auth=AuthConfig(
            app_id="app-id",
            app_key="app-key",
            enable_kso_sign=False,
            redirect_host="127.0.0.1",
            redirect_port=17935,
        ),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name="Finance"),
        sync=SyncConfig(
            auth_mode="user",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(watch_alpha), str(watch_beta)],
            recursive=True,
            debounce_seconds=1.0,
        ),
    )

    class FakeAuthStore:
        def load_user_session(self):
            return type(
                "Session",
                (),
                {
                    "token_type": "bearer",
                    "expires_at": 1234567890,
                },
            )()

    class FakeUserClient:
        def list_doclibs(self):
            return [{"name": "Finance", "drive_id": "drive-1"}]

    monkeypatch.setattr(cli, "_build_auth_store", lambda _config: FakeAuthStore())
    monkeypatch.setattr(cli, "_build_user_client", lambda _config: FakeUserClient())

    exit_code = cli.doctor_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "OK\tconfig" in output
    assert "OK\tauth_mode\tuser" in output
    assert "OK\twatch_paths\t2 path(s) ready" in output
    assert "OK\tuser_session" in output
    assert "OK\tdrive_id\tdrive-1" in output
    assert "OK\tdoclibs_access\t1 doclib(s) visible" in output
    assert "WARN\trecycle" in output
    assert "doctor summary: ok=6 warn=1 fail=0" in output


def test_doctor_command_reports_user_mode_failures(monkeypatch, tmp_path: Path, capsys) -> None:
    shared_one = tmp_path / "north" / "shared"
    shared_two = tmp_path / "south" / "shared"
    shared_one.mkdir(parents=True)
    shared_two.mkdir(parents=True)
    config = AppConfig(
        auth=AuthConfig(
            app_id="app-id",
            app_key="app-key",
            enable_kso_sign=False,
            redirect_host="127.0.0.1",
            redirect_port=17935,
        ),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            auth_mode="user",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(shared_one), str(shared_two)],
            recursive=True,
            debounce_seconds=1.0,
        ),
    )

    class FakeAuthStore:
        def load_user_session(self):
            return None

    monkeypatch.setattr(cli, "_build_auth_store", lambda _config: FakeAuthStore())

    exit_code = cli.doctor_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "FAIL\twatch_paths" in output
    assert "duplicate watch root name" in output
    assert "FAIL\tuser_session" in output
    assert "FAIL\tdrive_id" in output
    assert "WARN\tdoclibs_access" in output
    assert "doctor summary: ok=2 warn=2 fail=3" in output


def test_sync_status_command_prints_summary(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name="Finance"),
        sync=SyncConfig(
            auth_mode="user",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(
            paths=[str(tmp_path / "alpha"), str(tmp_path / "beta")],
            recursive=True,
            debounce_seconds=1.0,
        ),
    )

    class FakeStateStore:
        def list_all(self):
            return {
                "alpha/report.docx": type(
                    "Record",
                    (),
                    {
                        "status": "SYNCED",
                        "last_sync_at": 100,
                    },
                )(),
                "beta/report.docx": type(
                    "Record",
                    (),
                    {
                        "status": "CONFLICT",
                        "last_sync_at": 200,
                    },
                )(),
                "beta/old.docx": type(
                    "Record",
                    (),
                    {
                        "status": "RECYCLED",
                        "last_sync_at": 150,
                    },
                )(),
            }

    monkeypatch.setattr(cli, "_build_state_store", lambda _config: FakeStateStore())

    exit_code = cli.sync_status_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "auth_mode\tuser" in output
    assert "drive_id\tdrive-1" in output
    assert "root_path\tteam/docs" in output
    assert "watch_paths\t2" in output
    assert "records\t3" in output
    assert "status.CONFLICT\t1" in output
    assert "status.RECYCLED\t1" in output
    assert "status.SYNCED\t1" in output
    assert "last_sync_at\t200" in output


def test_sync_status_command_handles_empty_state(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            auth_mode="user",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    class FakeStateStore:
        def list_all(self):
            return {}

    monkeypatch.setattr(cli, "_build_state_store", lambda _config: FakeStateStore())

    exit_code = cli.sync_status_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "records\t0" in output
    assert "last_sync_at\tn/a" in output


def test_once_command_prints_sync_summary(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_build_state_store", lambda _config: "store")
    monkeypatch.setattr(cli, "_resolve_runtime_config", lambda cfg, _client: cfg)
    monkeypatch.setattr(cli, "_ensure_runtime_ready", lambda _config: True)
    monkeypatch.setattr(
        cli,
        "sync_once",
        lambda *_args: SyncRunResult(created=1, updated=2, recycled=3, conflicted=4, skipped=5),
    )

    exit_code = cli.once_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "created=1" in output
    assert "updated=2" in output
    assert "recycled=3" in output


def test_once_command_prints_value_error_from_sync_engine(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_build_state_store", lambda _config: "store")
    monkeypatch.setattr(cli, "_resolve_runtime_config", lambda cfg, _client: cfg)
    monkeypatch.setattr(cli, "_ensure_runtime_ready", lambda _config: True)
    monkeypatch.setattr(
        cli,
        "sync_once",
        lambda *_args: (_ for _ in ()).throw(ValueError("duplicate watch root name: shared")),
    )

    exit_code = cli.once_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "sync failed" in output
    assert "duplicate watch root name" in output


def test_recycle_list_command_prints_deleted_files(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    class FakeClient:
        def list_deleted_files(self, drive_id):
            assert drive_id == "drive-1"
            return [{"id": "deleted-1", "name": "report.docx"}]

    monkeypatch.setattr(cli, "_build_client", lambda _config: FakeClient())

    exit_code = cli.recycle_list_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "deleted-1" in output
    assert "report.docx" in output


def test_recycle_list_command_prints_http_error(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    request = httpx.Request("GET", "https://openapi.wps.cn/v7/deleted_files")
    response = httpx.Response(
        403,
        request=request,
        text='{"code":403013002,"msg":"组成员不存在"}',
    )

    class FakeClient:
        def list_deleted_files(self, drive_id):
            assert drive_id == "drive-1"
            raise httpx.HTTPStatusError("forbidden", request=request, response=response)

    monkeypatch.setattr(cli, "_build_client", lambda _config: FakeClient())

    exit_code = cli.recycle_list_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "recycle list failed" in output
    assert "403" in output
    assert "组成员不存在" in output


def test_doclibs_list_command_prints_doclib_entries(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    class FakeClient:
        def list_doclibs(self):
            return [
                {"name": "Finance", "drive_id": "drive-1"},
                {"name": "HR", "drive_id": "drive-2"},
            ]

    monkeypatch.setattr(cli, "_build_user_client", lambda _config: FakeClient())

    exit_code = cli.doclibs_list_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Finance" in output
    assert "drive-1" in output


def test_drive_status_command_prints_existing_grant(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    class FakeAuthStore:
        def load_drive_grant(self, drive_id):
            assert drive_id == "drive-1"
            return type(
                "Grant",
                (),
                {
                    "drive_id": "drive-1",
                    "subject_id": "sp-1",
                    "role_id": "manageable",
                    "granted_at": 1234567890,
                },
            )()

    monkeypatch.setattr(cli, "_build_auth_store", lambda _config: FakeAuthStore())

    exit_code = cli.drive_status_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "drive-1" in output
    assert "sp-1" in output


def test_drive_grant_command_grants_drive_and_prints_summary(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )
    calls = []

    class FakeDriveGrantService:
        def grant_drive(self, **kwargs):
            calls.append(kwargs)
            return type(
                "Grant",
                (),
                {
                    "drive_id": "drive-1",
                    "subject_id": "sp-1",
                    "role_id": "manageable",
                    "granted_at": 1234567890,
                },
            )()

    monkeypatch.setattr(cli, "_build_drive_grant_service", lambda _config: FakeDriveGrantService())

    exit_code = cli.drive_grant_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert calls == [
        {
            "drive_id": "drive-1",
            "role_id": "manageable",
            "subject_type": "service_principal",
            "member_tag": "app",
            "scope": "company",
            "overwrite": True,
        }
    ]
    assert "drive-1" in output
    assert "sp-1" in output


def test_auth_status_command_prints_not_logged_in(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    class FakeAuthStore:
        def load_user_session(self):
            return None

    monkeypatch.setattr(cli, "_build_auth_store", lambda _config: FakeAuthStore())

    exit_code = cli.auth_status_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "not logged in" in output


def test_auth_logout_command_clears_session(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )
    calls = []

    class FakeAuthStore:
        def delete_user_session(self):
            calls.append("delete")

    monkeypatch.setattr(cli, "_build_auth_store", lambda _config: FakeAuthStore())

    exit_code = cli.auth_logout_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert calls == ["delete"]
    assert "logged out" in output


def test_auth_login_command_runs_user_auth_service(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(
            app_id="app-id",
            app_key="app-key",
            enable_kso_sign=False,
            redirect_host="127.0.0.1",
            redirect_port=17935,
        ),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )
    calls = []

    class FakeUserAuthService:
        def login(self, **kwargs):
            calls.append(kwargs)
            return type(
                "Session",
                (),
                {
                    "token_type": "bearer",
                    "expires_at": 1234567890,
                },
            )()

    monkeypatch.setattr(cli, "_build_user_auth_service", lambda _config: FakeUserAuthService())

    exit_code = cli.auth_login_command(config)

    output = capsys.readouterr().out
    assert exit_code == 0
    assert calls == [
        {
            "scopes": [
                "kso.drive.readwrite",
                "kso.file.readwrite",
                "kso.file_permission.readwrite",
                "kso.doclib.read",
            ],
            "state": "wps-drive-sync",
        }
    ]
    assert "login complete" in output


def test_doclibs_resolve_command_writes_config_when_requested(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name="Finance"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )
    calls = []

    class FakeClient:
        def list_doclibs(self):
            return [{"name": "Finance", "drive_id": "drive-1"}]

    monkeypatch.setattr(cli, "_build_user_client", lambda _config: FakeClient())
    monkeypatch.setattr(
        cli,
        "update_remote_config",
        lambda path, *, drive_id, doclib_name=None: calls.append((str(path), drive_id, doclib_name)),
    )

    exit_code = cli.doclibs_resolve_command(
        config=config,
        config_path=config_path,
        name="Finance",
        write_config=True,
    )

    assert exit_code == 0
    assert calls == [(str(config_path), "drive-1", "Finance")]


def test_doclibs_bind_command_prompts_and_writes_choice(monkeypatch, tmp_path: Path) -> None:
    config_path = tmp_path / "config.toml"
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )
    writes = []

    class FakeClient:
        def list_doclibs(self):
            return [
                {"name": "Finance", "drive_id": "drive-1"},
                {"name": "HR", "drive_id": "drive-2"},
            ]

    monkeypatch.setattr(cli, "_build_user_client", lambda _config: FakeClient())
    monkeypatch.setattr("builtins.input", lambda _prompt: "2")
    monkeypatch.setattr(
        cli,
        "update_remote_config",
        lambda path, *, drive_id, doclib_name=None: writes.append((str(path), drive_id, doclib_name)),
    )

    exit_code = cli.doclibs_bind_command(config=config, config_path=config_path)

    assert exit_code == 0
    assert writes == [(str(config_path), "drive-2", "HR")]


def test_doclibs_list_command_requires_user_login(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    monkeypatch.setattr(
        cli,
        "_build_user_client",
        lambda _config: (_ for _ in ()).throw(RuntimeError("user auth session not found")),
    )

    exit_code = cli.doclibs_list_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "auth login" in output


def test_once_command_resolves_drive_id_from_doclib_name(monkeypatch, tmp_path: Path) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name="Finance"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )
    resolved_drive_ids = []

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_build_state_store", lambda _config: "store")
    monkeypatch.setattr(cli, "_ensure_runtime_ready", lambda _config: True)
    monkeypatch.setattr(
        cli,
        "_resolve_runtime_config",
        lambda config, client: AppConfig(
            auth=config.auth,
            remote=RemoteConfig(drive_id="drive-1", root_path=config.remote.root_path, doclib_name=config.remote.doclib_name),
            sync=config.sync,
            watch=config.watch,
        ),
    )
    monkeypatch.setattr(
        cli,
        "sync_once",
        lambda resolved, *_: resolved_drive_ids.append(resolved.remote.drive_id) or SyncRunResult(),
    )

    exit_code = cli.once_command(config)

    assert exit_code == 0
    assert resolved_drive_ids == ["drive-1"]


def test_resolve_runtime_config_uses_doclib_name_lookup(tmp_path: Path) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name="Finance"),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    class FakeClient:
        def list_doclibs(self):
            return [{"name": "Finance", "drive_id": "drive-1"}]

    resolved = cli._resolve_runtime_config(config, FakeClient())

    assert resolved is not None
    assert resolved.remote.drive_id == "drive-1"


def test_once_command_fails_when_no_drive_target_is_configured(monkeypatch, tmp_path: Path, capsys) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    class FakeClient:
        def list_doclibs(self):
            return []

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: FakeClient())

    exit_code = cli.once_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "missing target drive" in output


def test_once_command_fails_when_drive_grant_is_missing_in_app_mode(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            auth_mode="app",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_resolve_runtime_config", lambda cfg, _client: cfg)

    class FakeAuthStore:
        def load_drive_grant(self, drive_id):
            assert drive_id == "drive-1"
            return None

    monkeypatch.setattr(cli, "_build_auth_store", lambda _config: FakeAuthStore())

    exit_code = cli.once_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "drive grant" in output


def test_once_command_fails_when_user_login_is_missing_in_user_mode(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            auth_mode="user",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    monkeypatch.setattr(cli, "_build_runtime_client", lambda _config: "client")
    monkeypatch.setattr(cli, "_resolve_runtime_config", lambda cfg, _client: cfg)

    class FakeAuthStore:
        def load_user_session(self):
            return None

    monkeypatch.setattr(cli, "_build_auth_store", lambda _config: FakeAuthStore())

    exit_code = cli.once_command(config)

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "auth login" in output


def test_build_runtime_client_uses_user_client_in_user_mode(monkeypatch, tmp_path: Path) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            auth_mode="user",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    monkeypatch.setattr(cli, "_build_user_client", lambda _config: "user-client")
    monkeypatch.setattr(cli, "_build_client", lambda _config: "app-client")

    client = cli._build_runtime_client(config)

    assert client == "user-client"


def test_build_runtime_client_uses_app_client_in_app_mode(monkeypatch, tmp_path: Path) -> None:
    config = AppConfig(
        auth=AuthConfig(app_id="app-id", app_key="app-key", enable_kso_sign=False),
        remote=RemoteConfig(drive_id="drive-1", root_path="team/docs", doclib_name=""),
        sync=SyncConfig(
            auth_mode="app",
            delete_policy="recycle_bin",
            conflict_policy="keep_both",
            reconcile_interval=30,
            hash_algo="sha256",
            state_db_path=str(tmp_path / "state.db"),
        ),
        watch=WatchConfig(paths=[str(tmp_path)], recursive=True, debounce_seconds=1.0),
    )

    monkeypatch.setattr(cli, "_build_user_client", lambda _config: "user-client")
    monkeypatch.setattr(cli, "_build_client", lambda _config: "app-client")

    client = cli._build_runtime_client(config)

    assert client == "app-client"
