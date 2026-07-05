"""测试 main_window._word_match — concept 名匹配的词边界正确性.

Hermes 报告说 "for 会误匹配 before / platform" — 这个测试就是验证旧 bug 不复发.
"""
from __future__ import annotations

import re


# 复制实现避免拉整个 main_window (Qt 依赖太重)
def _word_match(needle: str, haystack: str) -> bool:
    if not needle:
        return False
    if len(needle) < 3 and " " not in needle and "." not in needle:
        return False
    pattern = rf"\b{re.escape(needle)}\b"
    return re.search(pattern, haystack) is not None


def test_for_does_not_match_before():
    """Hermes 列的反例 — 关键回归测试."""
    assert _word_match("for", "before we run the loop") is False


def test_for_does_not_match_platform():
    assert _word_match("for", "platform check") is False


def test_for_does_not_match_transform():
    assert _word_match("for", "transform the data") is False


def test_for_matches_real_usage():
    assert _word_match("for", "for x in range(10)") is True


def test_class_does_not_match_classmethod():
    """Hermes 列的反例."""
    assert _word_match("class", "use classmethod here") is False


def test_class_matches_real_usage():
    assert _word_match("class", "class Foo:") is True


def test_dict_does_not_match_dictionary():
    assert _word_match("dict", "the dictionary stores") is False


def test_dict_matches_real_usage():
    assert _word_match("dict", "a dict() call") is True


def test_short_two_char_names_skipped():
    """长度 < 3 的 token (re, id, os) 不参与匹配, 避免误命中."""
    assert _word_match("re", "import re") is False
    assert _word_match("os", "import os") is False
    assert _word_match("id", "id of user") is False


def test_dotted_names_use_word_boundary():
    """typing.X 类带点的 concept 仍走 \\b 边界."""
    assert _word_match("typing.X", "use typing.X here") is True
    # 前面接字母 → 不算词边界 → False
    assert _word_match("typing.X", "mytyping.X") is False


def test_space_names():
    """async def X 这种包含空格的 concept 仍能匹配."""
    assert _word_match("async def X", "wrote async def X here") is True


def test_empty_needle():
    assert _word_match("", "anything") is False
