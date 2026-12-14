from __future__ import annotations

import threading

import pytest

from emulens.scheduler import TaskScheduler


@pytest.fixture
def scheduler():
    instance = TaskScheduler()
    yield instance
    instance.shutdown()


def test_submit_runs_task_and_returns_result(scheduler) -> None:
    task_id = scheduler.submit("ocr", lambda: {"texts": ["ok"]})

    task = scheduler.wait(task_id, timeout=2)

    assert task["status"] == "success"
    assert task["result"] == {"texts": ["ok"], "task_id": task_id}
    assert task["attempts"] == 1
    assert task["duration_ms"] is not None


def test_retryable_failure_is_retried(scheduler) -> None:
    calls = {"count": 0}

    def flaky():
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("adb timeout")
        return "ok"

    task = scheduler.wait(scheduler.submit("x", flaky, max_retries=1), timeout=2)

    assert task["status"] == "success"
    assert task["attempts"] == 2


def test_value_error_is_not_retried(scheduler) -> None:
    calls = {"count": 0}

    def invalid():
        calls["count"] += 1
        raise ValueError("bad input")

    task = scheduler.wait(scheduler.submit("x", invalid, max_retries=3), timeout=2)

    assert task["status"] == "failed"
    assert task["attempts"] == 1
    assert "bad input" in task["error"]


def test_full_queue_rejects_without_leaving_task() -> None:
    instance = TaskScheduler(workers=0, max_queue_size=1)

    instance.submit("x", lambda: 1)
    with pytest.raises(RuntimeError, match="任务队列已满"):
        instance.submit("x", lambda: 2)

    assert instance.stats()["total"] == 1
    instance.shutdown()


def test_cancel_queued_task() -> None:
    instance = TaskScheduler(workers=0)
    task_id = instance.submit("x", lambda: 1)

    assert instance.cancel(task_id) is True
    assert instance.get(task_id)["status"] == "cancelled"
    assert instance.cancel(task_id) is False
    instance.shutdown()


def test_failure_does_not_block_other_tasks(scheduler) -> None:
    bad = scheduler.submit("x", lambda: (_ for _ in ()).throw(ValueError("bad")))
    good = scheduler.submit("x", lambda: {"ok": True})

    assert scheduler.wait(bad, timeout=2)["status"] == "failed"
    assert scheduler.wait(good, timeout=2)["status"] == "success"


def test_stats_aggregates_results(scheduler) -> None:
    ok = scheduler.submit("x", lambda: "ok")
    bad = scheduler.submit("x", lambda: (_ for _ in ()).throw(ValueError("bad")))
    scheduler.wait(ok, timeout=2)
    scheduler.wait(bad, timeout=2)

    stats = scheduler.stats()

    assert stats["total"] == 2
    assert stats["success"] == 1
    assert stats["failed"] == 1
    assert stats["failure_rate"] == 0.5
    assert stats["avg_duration_ms"] is not None
    assert stats["p95_duration_ms"] is not None

def test_tasks_on_same_device_run_serially() -> None:
    scheduler = TaskScheduler(workers=2)
    first_started = threading.Event()
    release_first = threading.Event()
    second_started = threading.Event()
    order: list[str] = []

    def first() -> None:
        first_started.set()
        release_first.wait(2)
        order.append("first")

    def second() -> None:
        second_started.set()
        order.append("second")

    first_id = scheduler.submit("flow", first, device={"serial": "s1"})
    assert first_started.wait(2)
    second_id = scheduler.submit("flow", second, device={"serial": "s1"})
    assert not second_started.wait(0.2)
    release_first.set()
    assert scheduler.wait(first_id, timeout=2)["status"] == "success"
    assert scheduler.wait(second_id, timeout=2)["status"] == "success"
    assert order == ["first", "second"]
    scheduler.shutdown()


def test_tasks_on_different_devices_run_concurrently() -> None:
    scheduler = TaskScheduler(workers=2)
    barrier = threading.Barrier(2)
    finished: list[str] = []

    def task(serial: str):
        def run() -> dict:
            barrier.wait(timeout=2)
            finished.append(serial)
            return {"serial": serial}

        return run

    task_ids = [
        scheduler.submit("flow", task(serial), device={"serial": serial})
        for serial in ("a", "b")
    ]
    for task_id in task_ids:
        assert scheduler.wait(task_id, timeout=3)["status"] == "success"
    assert sorted(finished) == ["a", "b"]
    scheduler.shutdown()


def test_cancel_running_task_stops_at_next_check(scheduler) -> None:
    from emulens.scheduler.scheduler import raise_if_cancelled

    started = threading.Event()
    release = threading.Event()

    def job():
        started.set()
        release.wait(2)
        raise_if_cancelled()
        return "unreachable"

    task_id = scheduler.submit("flow", job)
    assert started.wait(2)
    assert scheduler.cancel(task_id) is True
    release.set()

    task = scheduler.wait(task_id, timeout=2)

    assert task["status"] == "cancelled"
    assert task["attempts"] == 1


def test_task_cancelled_is_not_retried(scheduler) -> None:
    from emulens.scheduler.scheduler import TaskCancelled

    task_id = scheduler.submit(
        "x", lambda: (_ for _ in ()).throw(TaskCancelled("任务已取消")), max_retries=2
    )

    task = scheduler.wait(task_id, timeout=2)

    assert task["status"] == "cancelled"
    assert task["attempts"] == 1


def test_get_scheduler_reads_workers_env(monkeypatch) -> None:
    import emulens.scheduler as scheduler_module

    monkeypatch.setattr(scheduler_module, "_scheduler", None)
    monkeypatch.setenv("EMULENS_WORKERS", "3")

    instance = scheduler_module.get_scheduler()
    try:
        assert len(instance._workers) == 3
    finally:
        instance.shutdown()
