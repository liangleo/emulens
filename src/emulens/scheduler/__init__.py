from __future__ import annotations

import threading

from emulens.scheduler.scheduler import TaskScheduler

_scheduler: TaskScheduler | None = None
_lock = threading.Lock()


def get_scheduler() -> TaskScheduler:
    global _scheduler
    if _scheduler is None:
        with _lock:
            if _scheduler is None:
                _scheduler = TaskScheduler()
    return _scheduler


__all__ = ["TaskScheduler", "get_scheduler"]