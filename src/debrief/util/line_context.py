"""LineContext — 用户当前选中的代码行的上下文.

替代原本的 `tuple[str, int, str]` 裸 tuple, 字段不再靠注释记顺序.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LineContext:
    """用户在 code_panel 选中一行后, 传给 chat / curriculum 等模块的上下文.

    frozen=True 让它可哈希且不可变, 防止下游不小心改字段.
    """
    file_rel: str
    line: int
    line_text: str
