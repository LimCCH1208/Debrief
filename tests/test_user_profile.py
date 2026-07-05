"""测试 debrief_prompter.format_user_profile_block — 用户画像块拼装."""
from __future__ import annotations

from debrief.engine.debrief_prompter import format_user_profile_block


def test_none_returns_placeholder():
    out = format_user_profile_block(None)
    assert "暂无画像" in out


def test_empty_dict_returns_placeholder():
    out = format_user_profile_block({})
    assert "暂无画像" in out


def test_all_three_buckets_empty_returns_placeholder():
    out = format_user_profile_block(
        {"mastered": [], "learning": [], "pending": []}
    )
    assert "暂无画像" in out


def test_only_pending_renders():
    out = format_user_profile_block({"pending": ["dict", "for"]})
    assert "⬜" in out
    assert "dict" in out
    assert "for" in out
    # 没 mastered / learning 桶时, 不应该出现那两行
    assert "✅" not in out
    assert "🔶" not in out


def test_all_three_buckets_render():
    out = format_user_profile_block({
        "mastered": ["asyncio.run"],
        "learning": ["dict"],
        "pending": ["lambda"],
    })
    assert "✅" in out and "asyncio.run" in out
    assert "🔶" in out and "dict" in out
    assert "⬜" in out and "lambda" in out


def test_dedup_within_bucket():
    """同一桶里重复的 concept 只显示一次, 保序."""
    out = format_user_profile_block({
        "pending": ["dict", "dict", "for", "dict"],
    })
    # "dict" 应该只在 pending 行里出现一次
    pending_line = [l for l in out.splitlines() if "⬜" in l][0]
    assert pending_line.count("dict") == 1


def test_truncation_at_15():
    """每桶最多列 15 个, 防止 prompt 爆炸."""
    out = format_user_profile_block({
        "pending": [f"c{i}" for i in range(30)],
    })
    pending_line = [l for l in out.splitlines() if "⬜" in l][0]
    # c0..c14 应该都在 (15 个), c15+ 不在
    assert "c14" in pending_line
    assert "c15" not in pending_line


def test_sessions_count_renders_when_present():
    out = format_user_profile_block({
        "pending": ["x"],
        "total_sessions": 7,
    })
    assert "7" in out and "总复盘" in out


def test_no_sessions_line_when_absent_or_zero():
    out = format_user_profile_block({
        "pending": ["x"],
        "total_sessions": 0,
    })
    # 0 时不该渲染
    assert "总复盘" not in out


def test_template_header_present():
    """有效画像必须带头部 marker 让 LLM 知道这段是画像."""
    out = format_user_profile_block({"pending": ["x"]})
    assert "【用户学习画像" in out
