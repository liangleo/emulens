"""Bounded task queue with configurable workers and per-device serialization."""

from __future__ import annotations

import math
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

STATUSES = ("queued", "running", "success", "failed", "cancelled")


class TaskCancelled(Exception):
    """任务已被取消。"""


_local = threading.local()


def set_cancel_event(event: threading.Event | None) -> None:
    """登记当前线程执行的任务取消事件（worker 与流程 runner 共享线程）。"""
    _local.event = event


def cancel_requested() -> bool:
    event = getattr(_local, "event", None)
    return event is not None and event.is_set()


def raise_if_cancelled() -> None:
    if cancel_requested():
        raise TaskCancelled("任务已取消")


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class _Task:
    task_id: str
    kind: str
    fn: Callable[[], Any]
    device: dict[str, Any] | None
    max_retries: int
    status: str = "queued"
    attempts: int = 0
    created_at: str = field(default_factory=_now)
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: float | None = None
    result: Any = None
    error: str | None = None
    event: threading.Event = field(default_factory=threading.Event, repr=False)
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "kind": self.kind,
            "device": self.device,
            "status": self.status,
            "attempts": self.attempts,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_ms": self.duration_ms,
            "result": self.result,
            "error": self.error,
        }


class TaskScheduler:
    def __init__(self, workers: int = 1, max_queue_size: int = 100) -> None:
        self._queue: queue.Queue[_Task | None] = queue.Queue(maxsize=max_queue_size)
        self._tasks: dict[str, _Task] = {}
        self._lock = threading.Lock()
        # 同一台设备同时只允许一个任务，避免两条 flow 抢点击
        self._device_locks: dict[str, threading.Lock] = {}
        self._workers = [
            threading.Thread(target=self._work, daemon=True) for _ in range(workers)
        ]
        for worker in self._workers:
            worker.start()

    def submit(
        self,
        kind: str,
        fn: Callable[[], Any],
        *,
        device: dict[str, Any] | None = None,
        max_retries: int = 1,
    ) -> str:
        task = _Task(
            task_id=f"task-{uuid4().hex[:12]}",
            kind=kind,
            fn=fn,
            device=device,
            max_retries=max_retries,
        )
        with self._lock:
            self._tasks[task.task_id] = task
        try:
            self._queue.put_nowait(task)
        except queue.Full:
            with self._lock:
                self._tasks.pop(task.task_id, None)
            raise RuntimeError("任务队列已满") from None
        return task.task_id

    def get(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise KeyError(f"任务不存在：{task_id}")
            return task.to_dict()

    def wait(self, task_id: str, timeout: float | None = None) -> dict[str, Any]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise KeyError(f"任务不存在：{task_id}")
        task.event.wait(timeout)
        return self.get(task_id)

    def result(self, task_id: str) -> Any:
        task = self.wait(task_id)
        if task["status"] != "success":
            raise RuntimeError(task["error"] or f"任务状态：{task['status']}")
        return task["result"]

    def cancel(self, task_id: str) -> bool:
        """取消任务：排队中的立即取消，运行中的置位由执行方协作停止。"""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise KeyError(f"任务不存在：{task_id}")
            if task.status == "queued":
                task.status = "cancelled"
                task.finished_at = _now()
                task.event.set()
                return True
            if task.status == "running":
                task.cancel_event.set()
                return True
            return False

    def stats(self) -> dict[str, Any]:
        with self._lock:
            tasks = list(self._tasks.values())

        counts = {status: 0 for status in STATUSES}
        durations: list[float] = []
        devices: dict[str, dict[str, Any]] = {}
        by_device_durations: dict[str, list[float]] = {}

        for task in tasks:
            counts[task.status] = counts.get(task.status, 0) + 1
            serial = (task.device or {}).get("serial") or "-"
            bucket = devices.setdefault(
                serial, {"total": 0, "success": 0, "failed": 0, "cancelled": 0}
            )
            bucket["total"] += 1
            if task.status in bucket:
                bucket[task.status] += 1
            if task.duration_ms is not None:
                durations.append(task.duration_ms)
                by_device_durations.setdefault(serial, []).append(task.duration_ms)

        for serial, values in by_device_durations.items():
            devices[serial]["avg_duration_ms"] = round(sum(values) / len(values), 3)

        finished = counts["success"] + counts["failed"]
        return {
            "total": len(tasks),
            **counts,
            "avg_duration_ms": round(sum(durations) / len(durations), 3) if durations else None,
            "p95_duration_ms": _percentile(durations, 0.95),
            "failure_rate": round(counts["failed"] / finished, 4) if finished else None,
            "devices": devices,
        }

    def shutdown(self) -> None:
        for _ in self._workers:
            self._queue.put(None)
        for worker in self._workers:
            worker.join(timeout=1)

    def _work(self) -> None:
        while True:
            task = self._queue.get()
            try:
                if task is None:
                    return
                self._run(task)
            finally:
                self._queue.task_done()

    def _lock_for_device(self, serial: str) -> threading.Lock:
        with self._lock:
            lock = self._device_locks.get(serial)
            if lock is None:
                lock = threading.Lock()
                self._device_locks[serial] = lock
            return lock

    def _run(self, task: _Task) -> None:
        with self._lock:
            if task.status == "cancelled":
                task.event.set()
                return
            task.status = "running"
            task.started_at = _now()

        started = time.perf_counter()
        serial = (task.device or {}).get("serial")
        device_lock = self._lock_for_device(serial) if serial else None
        set_cancel_event(task.cancel_event)
        try:
            while True:
                task.attempts += 1
                try:
                    if device_lock is not None:
                        with device_lock:
                            result = task.fn()
                    else:
                        result = task.fn()
                except TaskCancelled:
                    with self._lock:
                        task.status = "cancelled"
                        task.error = "任务已取消"
                        task.finished_at = _now()
                        task.duration_ms = round(
                            (time.perf_counter() - started) * 1000, 3
                        )
                    task.event.set()
                    return
                except Exception as exc:
                    if task.attempts <= task.max_retries and _retryable(exc):
                        continue
                    with self._lock:
                        task.status = "failed"
                        task.error = str(exc) or exc.__class__.__name__
                        task.finished_at = _now()
                        task.duration_ms = round(
                            (time.perf_counter() - started) * 1000, 3
                        )
                    task.event.set()
                    return

                if isinstance(result, dict):
                    result["task_id"] = task.task_id
                with self._lock:
                    task.status = "success"
                    task.result = result
                    task.finished_at = _now()
                    task.duration_ms = round((time.perf_counter() - started) * 1000, 3)
                task.event.set()
                return
        finally:
            set_cancel_event(None)


def _retryable(exc: Exception) -> bool:
    if isinstance(exc, (ValueError, FileNotFoundError)):
        return False
    return isinstance(exc, (RuntimeError, TimeoutError, OSError))


def _percentile(values: list[float], ratio: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(ratio * len(ordered)) - 1)
    return round(ordered[index], 3)