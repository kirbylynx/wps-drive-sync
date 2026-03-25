import run_sync


def test_run_sync_forwards_args_to_cli(monkeypatch) -> None:
    calls = []

    monkeypatch.setattr(run_sync, "cli_main", lambda argv=None: calls.append(argv) or 0)

    exit_code = run_sync.main(["once", "--config", "config.toml"])

    assert exit_code == 0
    assert calls == [["once", "--config", "config.toml"]]
