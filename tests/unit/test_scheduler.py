from __future__ import annotations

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