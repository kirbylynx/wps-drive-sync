from wps_drive_sync.watch_service import WatchService, run_watch_loop
from watchdog.events import DirModifiedEvent, FileCreatedEvent, FileMovedEvent


def test_watch_service_debounces_burst_events() -> None:
    service = WatchService(debounce_seconds=2.0, reconcile_interval=30.0)

    service.record_event("report.docx", now=10.0)
    service.record_event("report.docx", now=11.0)

    assert service.pending_count == 1
    assert service.drain_if_due(now=12.5) == []
    assert service.drain_if_due(now=13.1) == ["report.docx"]


def test_watch_service_calls_recorded_callback() -> None:
    recorded = []
    service = WatchService(
        debounce_seconds=2.0,
        reconcile_interval=30.0,
        on_recorded=lambda relative_path: recorded.append(relative_path),
    )

    service.record_event("report.docx", now=10.0)

    assert recorded == ["report.docx"]


def test_watch_service_marks_reconcile_due_after_interval() -> None:
    service = WatchService(debounce_seconds=2.0, reconcile_interval=30.0)

    assert service.reconcile_due(now=29.0) is False
    assert service.reconcile_due(now=30.1) is True
    service.mark_reconciled(now=30.1)
    assert service.reconcile_due(now=59.0) is False


def test_watch_event_handler_normalizes_paths_and_ignores_directories(tmp_path) -> None:
    service = WatchService(debounce_seconds=2.0, reconcile_interval=30.0)
    handler = service.build_handler(root_path=str(tmp_path), clock=lambda: 10.0)

    handler.on_created(FileCreatedEvent(str(tmp_path / "nested" / "report.docx")))
    handler.on_moved(FileMovedEvent(str(tmp_path / "old.docx"), str(tmp_path / "new.docx")))
    handler.on_modified(DirModifiedEvent(str(tmp_path / "nested")))

    assert service.pending_count == 3
    assert service.drain_if_due(now=12.1) == ["nested/report.docx", "new.docx", "old.docx"]


def test_run_watch_loop_schedules_observer_and_syncs_due_events(tmp_path) -> None:
    scheduled = []
    sync_calls = []

    class FakeObserver:
        def schedule(self, handler, path, recursive):
            scheduled.append((handler, path, recursive))

        def start(self):
            scheduled[0][0].on_created(FileCreatedEvent(str(tmp_path / "report.docx")))

        def stop(self):
            sync_calls.append("stopped")

        def join(self, timeout=None):
            sync_calls.append("joined")

    times = iter([10.0, 10.0, 12.1])
    service = WatchService(debounce_seconds=2.0, reconcile_interval=30.0)

    run_watch_loop(
        watch_paths=[str(tmp_path)],
        recursive=True,
        service=service,
        sync_callback=lambda reason, paths: sync_calls.append((reason, paths)),
        observer=FakeObserver(),
        clock=lambda: next(times),
        sleep=lambda _seconds: None,
        max_cycles=1,
    )

    assert scheduled[0][1:] == (str(tmp_path), True)
    assert sync_calls == [("events", ["report.docx"]), "stopped", "joined"]


def test_run_watch_loop_triggers_periodic_reconcile_without_events(tmp_path) -> None:
    sync_calls = []

    class FakeObserver:
        def schedule(self, handler, path, recursive):
            return None

        def start(self):
            return None

        def stop(self):
            sync_calls.append("stopped")

        def join(self, timeout=None):
            sync_calls.append("joined")

    service = WatchService(debounce_seconds=2.0, reconcile_interval=30.0)

    run_watch_loop(
        watch_paths=[str(tmp_path)],
        recursive=True,
        service=service,
        sync_callback=lambda reason, paths: sync_calls.append((reason, paths)),
        observer=FakeObserver(),
        clock=iter([30.1, 60.2]).__next__,
        sleep=lambda _seconds: None,
        max_cycles=1,
    )

    assert sync_calls == [("reconcile", []), "stopped", "joined"]


def test_run_watch_loop_does_not_reconcile_immediately_after_start(tmp_path) -> None:
    sync_calls = []

    class FakeObserver:
        def schedule(self, handler, path, recursive):
            return None

        def start(self):
            return None

        def stop(self):
            sync_calls.append("stopped")

        def join(self, timeout=None):
            sync_calls.append("joined")

    service = WatchService(debounce_seconds=2.0, reconcile_interval=30.0)

    run_watch_loop(
        watch_paths=[str(tmp_path)],
        recursive=True,
        service=service,
        sync_callback=lambda reason, paths: sync_calls.append((reason, paths)),
        observer=FakeObserver(),
        clock=lambda: 100.0,
        sleep=lambda _seconds: None,
        max_cycles=1,
    )

    assert sync_calls == ["stopped", "joined"]
