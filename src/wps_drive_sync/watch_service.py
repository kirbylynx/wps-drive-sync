"""Debounce and reconcile scheduling helpers."""

from __future__ import annotations

from pathlib import Path
import time
from typing import Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler, FileSystemMovedEvent


class WatchService:
    """Track file events and periodic reconcile timing."""

    def __init__(
        self,
        *,
        debounce_seconds: float,
        reconcile_interval: float,
        on_recorded: Callable[[str], None] | None = None,
    ) -> None:
        self._debounce_seconds = debounce_seconds
        self._reconcile_interval = reconcile_interval
        self._pending: dict[str, float] = {}
        self._last_reconcile_at = 0.0
        self._on_recorded = on_recorded

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def record_event(self, relative_path: str, *, now: float) -> None:
        self._pending[relative_path] = now
        if self._on_recorded is not None:
            self._on_recorded(relative_path)

    def drain_if_due(self, *, now: float) -> list[str]:
        due = [
            relative_path
            for relative_path, last_seen in self._pending.items()
            if now - last_seen >= self._debounce_seconds
        ]
        for relative_path in due:
            self._pending.pop(relative_path, None)
        return sorted(due)

    def reconcile_due(self, *, now: float) -> bool:
        return now - self._last_reconcile_at >= self._reconcile_interval

    def mark_reconciled(self, *, now: float) -> None:
        self._last_reconcile_at = now

    def build_handler(
        self,
        *,
        root_path: str,
        clock: Callable[[], float],
    ) -> FileSystemEventHandler:
        return _WatchEventHandler(self, Path(root_path), clock)


class _WatchEventHandler(FileSystemEventHandler):
    def __init__(
        self,
        service: WatchService,
        root_path: Path,
        clock: Callable[[], float],
    ) -> None:
        self._service = service
        self._root_path = root_path.resolve()
        self._clock = clock

    def on_created(self, event: FileSystemEvent) -> None:
        self._record_path(event)

    def on_deleted(self, event: FileSystemEvent) -> None:
        self._record_path(event)

    def on_modified(self, event: FileSystemEvent) -> None:
        self._record_path(event)

    def on_moved(self, event: FileSystemMovedEvent) -> None:
        self._record_path(event)
        if not event.is_directory:
            self._record_raw_path(event.dest_path)

    def _record_path(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        self._record_raw_path(event.src_path)

    def _record_raw_path(self, raw_path: str) -> None:
        relative_path = Path(raw_path).resolve().relative_to(self._root_path).as_posix()
        self._service.record_event(relative_path, now=self._clock())


def run_watch_loop(
    *,
    watch_paths: list[str],
    recursive: bool,
    service: WatchService,
    sync_callback: Callable[[str, list[str]], None],
    observer,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    max_cycles: int | None = None,
    poll_interval: float = 0.5,
) -> None:
    for watch_path in watch_paths:
        handler = service.build_handler(root_path=watch_path, clock=clock)
        observer.schedule(handler, watch_path, recursive=recursive)

    observer.start()
    service.mark_reconciled(now=clock())
    cycles = 0
    try:
        while max_cycles is None or cycles < max_cycles:
            now = clock()
            due_paths = service.drain_if_due(now=now)
            if due_paths:
                sync_callback("events", due_paths)
                service.mark_reconciled(now=now)
            elif service.reconcile_due(now=now):
                sync_callback("reconcile", [])
                service.mark_reconciled(now=now)

            cycles += 1
            if max_cycles is None or cycles < max_cycles:
                sleep(poll_interval)
    finally:
        observer.stop()
        observer.join(timeout=1)
