"""通用 async-in-QThread 基类 — 消除 6 处重复的 event-loop 样板代码.

子类只需要实现:
  - async def _work() -> result_object        # 在新 event loop 里跑的真活
  - def _on_ok(result) -> None                # 主线程拿到结果时调 (emit signal 等)
  - def _on_err(exception) -> None            # 主线程拿到异常时调 (emit error signal)

run() 里统一处理:
  - 新建 event loop / set / shutdown async generators / close
  - 不让 asyncio "Task was destroyed but it is pending" 警告飘出来
"""
from __future__ import annotations

import asyncio
from typing import Any

from PySide6.QtCore import QThread
from loguru import logger


def worker_is_active(worker: object | None) -> bool:
    """Include a QThread request that was scheduled but has not entered run()."""
    if worker is None:
        return False
    if bool(getattr(worker, "_debrief_request_pending", False)):
        is_finished = getattr(worker, "isFinished", None)
        if callable(is_finished):
            try:
                if is_finished():
                    return False
            except RuntimeError:
                return False
        return True
    is_running = getattr(worker, "isRunning", None)
    if not callable(is_running):
        return False
    try:
        return bool(is_running())
    except RuntimeError:
        return False


class AsyncWorker(QThread):
    """QThread 子类: 在子线程里跑 async 函数 + 把结果/异常派回主线程.

    用法:
        class MyWorker(AsyncWorker):
            done = Signal(object)
            failed = Signal(str)
            async def _work(self):
                return await some_async()
            def _on_ok(self, result):
                self.done.emit(result)
            def _on_err(self, e):
                self.failed.emit(str(e))
    """

    async def _work(self) -> Any:
        raise NotImplementedError("AsyncWorker 子类必须实现 async def _work()")

    def _on_ok(self, result: Any) -> None:
        raise NotImplementedError("AsyncWorker 子类必须实现 _on_ok(result)")

    def _on_err(self, error: Exception) -> None:
        raise NotImplementedError("AsyncWorker 子类必须实现 _on_err(error)")

    def request_stop(self) -> None:
        """Cooperatively cancel the active asyncio task from the Qt thread."""
        self.requestInterruption()
        loop = getattr(self, "_async_loop", None)
        task = getattr(self, "_async_task", None)
        if loop is None or task is None or loop.is_closed() or task.done():
            return
        try:
            loop.call_soon_threadsafe(task.cancel)
        except RuntimeError:
            # The worker may finish between the state check and this callback.
            pass

    # ----- Qt 入口, 子类一般不要覆盖 -----
    def run(self) -> None:
        if self.isInterruptionRequested():
            return
        self._debrief_last_error = None
        try:
            loop = asyncio.new_event_loop()
            self._async_loop = loop
            asyncio.set_event_loop(loop)
            try:
                task = loop.create_task(self._work())
                self._async_task = task
                result = loop.run_until_complete(task)
                self._on_ok(result)
            except asyncio.CancelledError:
                logger.info("AsyncWorker {} 已取消", type(self).__name__)
            finally:
                self._async_task = None
                # 先 shutdown async generators 再 close, 避免 "Task pending" warning
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                except Exception:
                    pass
                loop.close()
                self._async_loop = None
        except Exception as e:
            self._debrief_last_error = e
            logger.exception("AsyncWorker {} 失败", type(self).__name__)
            try:
                self._on_err(e)
            except Exception:
                logger.exception("_on_err 自身又挂了, swallow")
