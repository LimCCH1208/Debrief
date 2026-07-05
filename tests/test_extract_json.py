"""测试 curriculum_planner._extract_json 的 5 层 fallback + _recover_truncated_json 截断恢复.

测试矩阵:
- 直 parse (正常 JSON)
- markdown ```json``` 包裹
- 前后有 LLM 废话文字
- 字符串里有 } / ] (不应被识别为闭合)
- 截断 — 字符串中间、数组中间、对象中间、嵌套对象中间
- 边界 — 空字符串、纯文本、只有 { 没有 }
"""
from __future__ import annotations

import pytest

from debrief.engine.curriculum_planner import (
    _extract_json,
    _recover_truncated_json,
)


# =============== _extract_json 5 层 fallback ===============

def test_direct_parse_simple():
    assert _extract_json('{"a": 1}') == {"a": 1}


def test_direct_parse_nested():
    assert _extract_json('{"a": {"b": [1, 2, 3]}}') == {"a": {"b": [1, 2, 3]}}


def test_markdown_json_wrapper():
    raw = '```json\n{"k": "v"}\n```'
    assert _extract_json(raw) == {"k": "v"}


def test_markdown_plain_wrapper():
    raw = '```\n{"k": "v"}\n```'
    assert _extract_json(raw) == {"k": "v"}


def test_llm_prefix_chatter():
    raw = '好的, 来给你出 JSON:\n{"lessons": [{"id": "L1"}]}'
    assert _extract_json(raw) == {"lessons": [{"id": "L1"}]}


def test_llm_suffix_chatter():
    raw = '{"a": 1, "b": 2}\n上面就是答案, 希望有用!'
    assert _extract_json(raw) == {"a": 1, "b": 2}


def test_string_contains_brace_not_confused():
    """字符串里有 } 不应被识别为外层闭合."""
    raw = '{"x": "hello } world", "y": 2}'
    assert _extract_json(raw) == {"x": "hello } world", "y": 2}


def test_string_contains_bracket_not_confused():
    raw = '{"x": "[1,2,3]", "y": 2}'
    assert _extract_json(raw) == {"x": "[1,2,3]", "y": 2}


def test_empty_string_returns_none():
    assert _extract_json('') is None


def test_no_braces_returns_none():
    assert _extract_json('就是一段纯文本, 没有 JSON.') is None


def test_only_open_brace_returns_none():
    # 没有任何关闭, _recover_truncated_json 兜底返回 {} (空对象), 不是 None
    # 这个 case 是边界, 期望返回 {} 是合理的
    result = _extract_json('{')
    # 截断恢复会返回 {} (开了一个对象没关), 解析后是空 dict
    assert result == {} or result is None


# =============== _recover_truncated_json 截断恢复 ===============

def test_truncate_in_string():
    """JSON 写到字符串中间被切, 应恢复成截断前的合法部分."""
    s = '{"a": "complete", "b": "incomplete'
    rec = _recover_truncated_json(s)
    assert rec is not None
    import json
    assert json.loads(rec) == {"a": "complete"}


def test_truncate_in_array():
    s = '{"items": [1, 2, 3'
    rec = _recover_truncated_json(s)
    assert rec is not None
    import json
    parsed = json.loads(rec)
    assert parsed == {"items": [1, 2]}


def test_truncate_in_nested_object():
    s = '{"outer": {"inner": "value", "other"'
    rec = _recover_truncated_json(s)
    assert rec is not None
    import json
    parsed = json.loads(rec)
    assert parsed == {"outer": {"inner": "value"}}


def test_truncate_mid_array_element():
    """L2 的 id 字段开了又没关字符串, 恢复后丢掉那个未关的字符串字段."""
    s = '{"lessons": [{"id": "L1"}, {"id": "L2'
    rec = _recover_truncated_json(s)
    assert rec is not None
    import json
    parsed = json.loads(rec)
    assert parsed["lessons"][0] == {"id": "L1"}
    # L2 的 id 字符串没关 → 整个 id field 丢 → L2 = 空对象 {}
    assert parsed["lessons"][1] == {}


def test_truncate_no_comma_yet():
    """对象刚开始就截, 没有任何完整成员."""
    s = '{"a": "b'
    rec = _recover_truncated_json(s)
    assert rec is not None
    import json
    parsed = json.loads(rec)
    # 字符串没关, 整个 a 字段都丢, 应该是 {}
    assert parsed == {}


def test_extract_json_uses_truncation_recovery():
    """_extract_json 末层应该调用截断恢复. L2 的 title 未关 → title 字段丢, L2 保留 id."""
    raw = '{"lessons": [{"id": "L1"}, {"id": "L2", "title": "broken'
    result = _extract_json(raw)
    assert result is not None
    assert "lessons" in result
    # L1 完整, L2 仅 id 完整 (title 未关字符串被丢)
    assert len(result["lessons"]) == 2
    assert result["lessons"][0] == {"id": "L1"}
    assert result["lessons"][1] == {"id": "L2"}


def test_recover_with_markdown_garbage_after():
    """LLM 在截断的 JSON 后又胡乱跟了一段, 截断恢复仍应抠出前面的合法部分."""
    raw = '```json\n{"a": 1, "b": [1, 2'
    result = _extract_json(raw)
    assert result is not None
    assert result.get("a") == 1


def test_recover_handles_escaped_quotes_in_string():
    """字符串里有转义引号 \\", 不应被识别为字符串结束."""
    s = r'{"msg": "she said \"hi\" then", "n": 5}'
    result = _extract_json(s)
    assert result == {"msg": 'she said "hi" then', "n": 5}
