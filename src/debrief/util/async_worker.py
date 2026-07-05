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

    # ----- Qt 入口, 子类一般不要覆盖 -----
    def run(self) -> None:
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(self._work())
                self._on_ok(result)
            finally:
                # 先 shutdown async generators 再 close, 避免 "Task pending" warning
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                except Exception:
                    pass
                loop.close()
        except Exception as e:
            logger.exception("AsyncWorker {} 失败", type(self).__name__)
            try:
                self._on_err(e)
            except Exception:
                logger.exception("_on_err 自身又挂了, swallow")
