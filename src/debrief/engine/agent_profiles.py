"""Shared source profiles for AI development agents.

The app can discover only the tools present on the current machine, but the UI
language should not be limited to that local sample.  This registry gives every
known or future source a stable display profile: name, code, restrained accent,
and short memory-source description.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentProfile:
    id: str
    name: str
    code: str
    accent: str
    blurb: str
    family: str = "generic"
    asset_names: tuple[str, ...] = ()
    local_paths: tuple[str, ...] = ()
    memory_roots: tuple[str, ...] = ()

    @property
    def color_rgb(self) -> tuple[int, int, int]:
        return _hex_to_rgb(self.accent)


_KNOWN_PROFILES: tuple[AgentProfile, ...] = (
    AgentProfile(
        "claude_code",
        "Claude Code",
        "CC",
        "#C9D7DA",
        "对话项目线索",
        "conversation",
        ("claude.png",),
    ),
    AgentProfile(
        "codex",
        "Codex",
        "CX",
        "#F0F3EA",
        "本机工作区记忆",
        "workspace",
        ("openai.png",),
    ),
    AgentProfile(
        "cursor",
        "Cursor",
        "CR",
        "#AFC6CF",
        "编辑器开发轨迹",
        "ide",
        ("cursor.ico",),
    ),
    AgentProfile(
        "vscode",
        "VSCode",
        "VS",
        "#9DB8C8",
        "最近工作区",
        "ide",
        ("vscode.ico",),
        (
            r"C:\Users\17583\AppData\Local\Programs\Microsoft VS Code\resources\app\resources\win32\code_70x70.png",
        ),
    ),
    AgentProfile(
        "hermes",
        "Hermes",
        "HM",
        "#BBB2C8",
        "会话待绑定",
        "session",
        (),
        (r"C:\Users\17583\.hermes-desktop\hermes.ico",),
    ),
    AgentProfile(
        "qoder",
        "Qoder",
        "QD",
        "#B9CAD1",
        "代理编码记忆",
        "ide",
        memory_roots=("~/.qoder", "~/Library/Application Support/Qoder"),
    ),
    AgentProfile(
        "zcode",
        "ZCode",
        "ZC",
        "#B7C3D8",
        "代码智能体轨迹",
        "ide",
        memory_roots=("~/.zcode", "~/Library/Application Support/ZCode"),
    ),
    AgentProfile(
        "openclaw",
        "OpenClaw",
        "OC",
        "#B9C8BF",
        "开源 agent 轨迹",
        "open",
        memory_roots=("~/.openclaw", "~/Library/Application Support/OpenClaw"),
    ),
    AgentProfile(
        "trae",
        "Trae",
        "TR",
        "#C0B9D1",
        "AI IDE 开发轨迹",
        "ide",
        memory_roots=("~/.trae", "~/Library/Application Support/Trae"),
    ),
    AgentProfile(
        "windsurf",
        "Windsurf",
        "WS",
        "#AFC4C9",
        "编辑器协作轨迹",
        "ide",
        memory_roots=("~/.windsurf", "~/.codeium/windsurf", "~/Library/Application Support/Windsurf"),
    ),
    AgentProfile(
        "zed",
        "Zed AI",
        "ZD",
        "#B7C3D8",
        "AI IDE 开发轨迹",
        "ide",
        memory_roots=("~/.zed", "~/Library/Application Support/Zed"),
    ),
    AgentProfile(
        "augment",
        "Augment",
        "AG",
        "#B9CAD1",
        "代码智能体轨迹",
        "ide",
        memory_roots=("~/.augment", "~/Library/Application Support/Augment"),
    ),
    AgentProfile(
        "void",
        "Void",
        "VD",
        "#AFC6CF",
        "开源 IDE 开发轨迹",
        "ide",
        memory_roots=("~/.void", "~/Library/Application Support/Void"),
    ),
    AgentProfile(
        "pearai",
        "PearAI",
        "PA",
        "#B9C8BF",
        "开源 IDE 开发轨迹",
        "ide",
        memory_roots=("~/.pearai", "~/Library/Application Support/PearAI"),
    ),
    AgentProfile(
        "continue",
        "Continue",
        "CT",
        "#C6C9BD",
        "开源上下文轨迹",
        "extension",
        memory_roots=("~/.continue", "~/Library/Application Support/Continue"),
    ),
    AgentProfile(
        "cline",
        "Cline",
        "CL",
        "#BFC7D5",
        "任务代理记忆",
        "agent",
        memory_roots=("~/.cline", "~/Library/Application Support/Code/User/globalStorage/saoudrizwan.claude-dev"),
    ),
    AgentProfile(
        "roo_code",
        "Roo Code",
        "RC",
        "#C4C0D0",
        "任务代理记忆",
        "agent",
        memory_roots=("~/.roo", "~/Library/Application Support/Code/User/globalStorage/rooveterinaryinc.roo-cline"),
    ),
    AgentProfile(
        "aider",
        "Aider",
        "AD",
        "#C7C2B8",
        "终端协作轨迹",
        "terminal",
        memory_roots=("~/.aider",),
    ),
    AgentProfile(
        "opencode",
        "OpenCode",
        "OP",
        "#C6C9BD",
        "终端协作轨迹",
        "terminal",
        memory_roots=("~/.opencode", "~/Library/Application Support/OpenCode"),
    ),
    AgentProfile(
        "gemini_cli",
        "Gemini CLI",
        "GC",
        "#B7C3D8",
        "终端协作轨迹",
        "terminal",
        memory_roots=("~/.gemini", "~/.config/gemini", "~/Library/Application Support/Gemini"),
    ),
    AgentProfile(
        "crush",
        "Crush",
        "CS",
        "#C7C2B8",
        "终端协作轨迹",
        "terminal",
        memory_roots=("~/.crush", "~/Library/Application Support/Crush"),
    ),
    AgentProfile(
        "devin",
        "Devin",
        "DV",
        "#C4C0D0",
        "任务代理记忆",
        "agent",
        memory_roots=("~/.devin", "~/Library/Application Support/Devin"),
    ),
    AgentProfile(
        "jules",
        "Jules",
        "JL",
        "#BFC7D5",
        "任务代理记忆",
        "agent",
        memory_roots=("~/.jules", "~/Library/Application Support/Jules"),
    ),
    AgentProfile(
        "replit_agent",
        "Replit Agent",
        "RA",
        "#B9C9C8",
        "任务代理记忆",
        "agent",
        memory_roots=("~/.replit", "~/Library/Application Support/Replit"),
    ),
    AgentProfile(
        "github_copilot",
        "GitHub Copilot",
        "GH",
        "#B4CBBF",
        "编辑器补全记忆",
        "assistant",
        memory_roots=(
            "~/Library/Application Support/Code/User/globalStorage/github.copilot",
            "~/Library/Application Support/Code/User/globalStorage/github.copilot-chat",
        ),
    ),
    AgentProfile(
        "kiro",
        "Kiro",
        "KR",
        "#C7C8D2",
        "规格驱动轨迹",
        "agent",
        memory_roots=("~/.kiro", "~/Library/Application Support/Kiro"),
    ),
    AgentProfile(
        "tabnine",
        "Tabnine",
        "TN",
        "#B9C9C8",
        "代码补全记忆",
        "assistant",
        memory_roots=("~/.tabnine", "~/Library/Application Support/TabNine"),
    ),
)

_PROFILE_BY_ID = {profile.id: profile for profile in _KNOWN_PROFILES}

_ALIASES = {
    "claude": "claude_code",
    "claude_cli": "claude_code",
    "claude_code_cli": "claude_code",
    "openai_codex": "codex",
    "codex_cli": "codex",
    "cursor_ide": "cursor",
    "vs_code": "vscode",
    "visual_studio_code": "vscode",
    "qoder_ide": "qoder",
    "z_code": "zcode",
    "open_claw": "openclaw",
    "trae_ai": "trae",
    "zed_ai": "zed",
    "zed_agent": "zed",
    "void_ai": "void",
    "pear_ai": "pearai",
    "pear_ai_editor": "pearai",
    "augment_code": "augment",
    "augment_ai": "augment",
    "open_code": "opencode",
    "opencode_cli": "opencode",
    "gemini": "gemini_cli",
    "gemini_cli": "gemini_cli",
    "google_gemini_cli": "gemini_cli",
    "crush_cli": "crush",
    "devin_ai": "devin",
    "jules_ai": "jules",
    "replit": "replit_agent",
    "replit_ai": "replit_agent",
    "roo": "roo_code",
    "roo_code_cli": "roo_code",
    "github_copilot_chat": "github_copilot",
    "copilot": "github_copilot",
}

_UNKNOWN_ACCENTS = (
    "#AFC6CF",
    "#B9C8BF",
    "#C0B9D1",
    "#C7C2B8",
    "#B7C3D8",
    "#C6C9BD",
    "#B9C9C8",
    "#C4C0D0",
)


def all_known_profiles() -> tuple[AgentProfile, ...]:
    return _KNOWN_PROFILES


def known_profile_ids() -> tuple[str, ...]:
    return tuple(profile.id for profile in _KNOWN_PROFILES)


def normalize_agent_id(value: str | None) -> str:
    raw = (value or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    normalized = normalized or "agent"
    return _ALIASES.get(normalized, normalized)


def profile_for_agent(agent_id: str | None, name: str | None = None) -> AgentProfile:
    normalized = normalize_agent_id(agent_id or name)
    profile = _PROFILE_BY_ID.get(normalized)
    if profile is not None:
        return profile

    display_name = _display_name(name or agent_id or normalized)
    family = _infer_family(normalized, display_name)
    return AgentProfile(
        id=normalized,
        name=display_name,
        code=_derive_code(display_name),
        accent=_accent_for_unknown(normalized),
        blurb=_blurb_for_family(display_name, family),
        family=family,
    )


def _infer_family(agent_id: str, display_name: str) -> str:
    text = f"{agent_id} {display_name}".lower()
    if any(token in text for token in ("qoder", "zcode", "zed", "trae", "cursor", "windsurf", "void", "pear", "augment", "ide", "editor")):
        return "ide"
    if any(token in text for token in ("cli", "terminal", "shell", "aider", "gemini", "crush", "opencode")):
        return "terminal"
    if any(token in text for token in ("copilot", "assistant", "tabnine", "completion")):
        return "assistant"
    if any(token in text for token in ("extension", "plugin", "continue")):
        return "extension"
    if any(token in text for token in ("open", "claw", "fork")):
        return "open"
    if any(token in text for token in ("agent", "cline", "roo", "jules", "devin", "os")):
        return "agent"
    return "generic"


def _blurb_for_family(display_name: str, family: str) -> str:
    return {
        "ide": "AI IDE 开发轨迹",
        "terminal": "终端协作轨迹",
        "assistant": "代码智能体记忆",
        "extension": "编辑器扩展记忆",
        "open": "开源 agent 轨迹",
        "agent": "任务代理记忆",
    }.get(family, f"{display_name} 项目记忆来源")


def _display_name(value: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", value)
    if not tokens:
        return "Agent"
    return " ".join(_display_token(token) for token in tokens)


def _display_token(token: str) -> str:
    lower = token.lower()
    if lower in {"ai", "api", "cli", "ide", "llm", "ui", "ux", "os"}:
        return lower.upper()
    if token.isupper() or any(ch.isdigit() for ch in token):
        return token
    return token[:1].upper() + token[1:]


def _derive_code(display_name: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", display_name)
    if len(tokens) >= 2:
        code = "".join(token[0] for token in tokens[:2])
    elif tokens:
        code = tokens[0][:2]
    else:
        code = "AI"
    code = re.sub(r"[^A-Za-z0-9]", "", code).upper()
    return (code + "AI")[:2]


def _accent_for_unknown(agent_id: str) -> str:
    digest = hashlib.sha1(agent_id.encode("utf-8")).digest()
    return _UNKNOWN_ACCENTS[digest[0] % len(_UNKNOWN_ACCENTS)]


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    raw = color.strip().lstrip("#")
    if len(raw) != 6:
        return (190, 198, 204)
    return tuple(int(raw[index:index + 2], 16) for index in (0, 2, 4))
