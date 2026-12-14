from __future__ import annotations

import os
import threading

from emulens.scheduler.scheduler import TaskScheduler

_scheduler: TaskScheduler | None = None
_lock = threading.Lock()


def get_scheduler() -> TaskScheduler:
    global _scheduler
    if _scheduler is None:
        with _lock:
            if _scheduler is None:
                # EMULENS_WORKERS>1 时多台设备真并行；同设备由 scheduler 内部串行
                workers = max(1, int(os.environ.get("EMULENS_WORKERS", "1")))
                _scheduler = TaskScheduler(workers=workers)
    return _scheduler


__all__ = ["TaskScheduler", "get_scheduler"]