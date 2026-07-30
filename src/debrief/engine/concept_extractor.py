"""Python AST + Pygments token stream → 多语言代码概念提取。

输出格式：[{"name": str, "file": str, "line": int, "kind": str}]
kind: import / variable / async_def / function_def / class_def / interface_def /
decorator / context_mgr / call
"""
from __future__ import annotations

import ast
import re
from bisect import bisect_right
from collections import defaultdict, deque
from collections.abc import Callable
from pathlib import Path

from loguru import logger
from pygments.lexers import get_lexer_for_filename
from pygments.token import Comment, Keyword, Name, String, Text, Token
from pygments.util import ClassNotFound

from .project_scanner import PROGRAMMING_CODE_EXTENSIONS


STDLIB_CALLS_OF_INTEREST = {
    "asyncio.wait_for", "asyncio.create_task", "asyncio.gather", "asyncio.run",
    "asyncio.sleep", "asyncio.Queue", "asyncio.Event", "asyncio.Lock",
    "subprocess.run", "subprocess.Popen", "subprocess.check_output",
    "threading.Lock", "threading.RLock", "threading.Thread",
    "contextlib.contextmanager", "contextlib.suppress",
    "functools.lru_cache", "functools.partial", "functools.wraps",
    "dataclasses.dataclass", "dataclasses.field",
    "pathlib.Path",
    "json.loads", "json.dumps",
    "sqlite3.connect",
}


class _Visitor(ast.NodeVisitor):
    def __init__(self, file_rel: str):
        self.file_rel = file_rel
        self.found: list[dict] = []

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.found.append({
                "name": alias.name, "file": self.file_rel, "line": node.lineno, "kind": "import",
            })

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = node.module or ""
        for alias in node.names:
            full = f"{mod}.{alias.name}" if mod else alias.name
            self.found.append({
                "name": full, "file": self.file_rel, "line": node.lineno, "kind": "import",
            })

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.found.append({
            "name": node.name, "file": self.file_rel, "line": node.lineno, "kind": "class_def",
        })
        for d in node.decorator_list:
            dn = _qualname(d)
            if dn:
                self.found.append({
                    "name": dn, "file": self.file_rel, "line": getattr(d, "lineno", node.lineno), "kind": "decorator",
                })
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self.found.append({
            "name": f"async def {node.name}", "file": self.file_rel, "line": node.lineno, "kind": "async_def",
        })
        for d in node.decorator_list:
            dn = _qualname(d)
            if dn:
                self.found.append({
                    "name": dn, "file": self.file_rel, "line": getattr(d, "lineno", node.lineno), "kind": "decorator",
                })
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.found.append({
            "name": node.name, "file": self.file_rel, "line": node.lineno, "kind": "function_def",
        })
        for d in node.decorator_list:
            dn = _qualname(d)
            if dn:
                self.found.append({
                    "name": dn, "file": self.file_rel, "line": getattr(d, "lineno", node.lineno), "kind": "decorator",
                })
        self.generic_visit(node)

    def visit_With(self, node: ast.With) -> None:
        for item in node.items:
            cn = _qualname(item.context_expr)
            if cn:
                self.found.append({
                    "name": cn, "file": self.file_rel, "line": node.lineno, "kind": "context_mgr",
                })
        self.generic_visit(node)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        for item in node.items:
            cn = _qualname(item.context_expr)
            if cn:
                self.found.append({
                    "name": f"async {cn}", "file": self.file_rel, "line": node.lineno, "kind": "context_mgr",
                })
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        qn = _qualname(node.func)
        if qn and qn in STDLIB_CALLS_OF_INTEREST:
            self.found.append({
                "name": qn, "file": self.file_rel, "line": node.lineno, "kind": "call",
            })
        self.generic_visit(node)


def _qualname(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _qualname(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Call):
        return _qualname(node.func)
    return None


_DECLARATION_KINDS = {
    "class": "class_def",
    "interface": "interface_def",
    "struct": "struct_def",
    "enum": "enum_def",
    "function": "function_def",
    "func": "function_def",
    "fn": "function_def",
    "fun": "function_def",
    "def": "function_def",
}
_JS_LIKE_EXTENSIONS = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}
_JS_DECLARATION_KEYWORDS = frozenset({
    "class", "interface", "enum", "function",
})
_JS_SIGNIFICANT_TOKEN = re.compile(
    r"""
    (?P<comment>//[^\r\n]*|/\*.*?\*/)
    |(?P<string>
        '(?:\\.|[^'\\\r\n])*'
        |"(?:\\.|[^"\\\r\n])*"
        |`(?:\\.|[^`\\])*`
    )
    |(?P<identifier>(?:[$_]|[^\W\d])[$\w]*)
    |(?P<arrow>=>)
    |(?P<semicolon>;)
    |(?P<other>\S)
    """,
    re.DOTALL | re.VERBOSE,
)
_MAX_CONCEPTS_PER_FILE = 240
_MAX_LEARNING_CONCEPTS = 320
_MAX_EVIDENCE_PER_CONCEPT = 5
_LEARNING_KIND_PRIORITY = {
    "async_def": 0,
    "class_def": 1,
    "interface_def": 1,
    "struct_def": 1,
    "enum_def": 1,
    "variable": 2,
    "context_mgr": 2,
    "decorator": 2,
    "call": 2,
    "import": 3,
    "function_def": 4,
}
_LEARNING_KIND_WEIGHT = {
    "async_def": 2,
    "class_def": 3,
    "interface_def": 2,
    "struct_def": 2,
    "enum_def": 2,
    "variable": 1,
    "context_mgr": 1,
    "decorator": 1,
    "call": 1,
    "import": 2,
    "function_def": 4,
}
_CORE_SOURCE_DIRECTORIES = frozenset({"src", "app", "lib"})
_AUXILIARY_SOURCE_DIRECTORIES = frozenset({
    "test",
    "tests",
    "fixture",
    "fixtures",
    "__snapshots__",
})


def _line_starts(source: str) -> list[int]:
    starts = [0]
    starts.extend(index + 1 for index, char in enumerate(source) if char == "\n")
    return starts


def _js_like_concepts(source: str, file_rel: str) -> list[dict]:
    """Extract the small teaching vocabulary without a full syntax highlighter."""
    starts = _line_starts(source)
    significant: list[tuple[int, str, str]] = []
    skip_until = 0

    def regex_literal_end(start: int) -> int | None:
        escaped = False
        in_character_class = False
        for position in range(start + 1, len(source)):
            char = source[position]
            if escaped:
                escaped = False
                continue
            if char == "\\":
                escaped = True
                continue
            if char in "\r\n":
                return None
            if char == "[":
                in_character_class = True
                continue
            if char == "]":
                in_character_class = False
                continue
            if char == "/" and not in_character_class:
                position += 1
                while position < len(source) and source[position].isalpha():
                    position += 1
                return position
        return None

    for match in _JS_SIGNIFICANT_TOKEN.finditer(source):
        if match.start() < skip_until:
            continue
        token_kind = match.lastgroup
        if token_kind == "comment":
            continue
        value = match.group()
        if value == "/":
            previous = significant[-1][2].casefold() if significant else ""
            if not significant or previous in {
                "=", "(", "[", "{", ",", ":", ";", "!", "?", "&&", "||",
                "return", "case", "throw", "=>",
            }:
                end = regex_literal_end(match.start())
                if end is not None:
                    significant.append(
                        (match.start(), "other", source[match.start():end]),
                    )
                    skip_until = end
                    continue
        if token_kind == "identifier":
            lowered = value.casefold()
            if lowered in _JS_DECLARATION_KEYWORDS or lowered in {
                "async", "import", "const", "let", "var",
            }:
                token_kind = "keyword"
            else:
                token_kind = "name"
        significant.append((match.start(), token_kind or "other", value))

    found: list[dict] = []
    seen: set[tuple[str, int, str]] = set()

    def add(name: str, offset: int, kind: str) -> None:
        clean = name.strip().strip("'\"`")
        if not clean:
            return
        line = bisect_right(starts, offset)
        key = (clean, line, kind)
        if key in seen or len(found) >= _MAX_CONCEPTS_PER_FILE:
            return
        seen.add(key)
        found.append({"name": clean, "file": file_rel, "line": line, "kind": kind})

    def direct_arrow_initializer_async(
        window: list[tuple[int, str, str]],
    ) -> bool | None:
        assignment = next(
            (index for index, item in enumerate(window) if item[2] == "="),
            None,
        )
        if assignment is None:
            return None
        initializer = window[assignment + 1:]
        is_async = bool(
            initializer and initializer[0][2].casefold() == "async"
        )
        if initializer and initializer[0][2].casefold() == "async":
            initializer = initializer[1:]
        if len(initializer) >= 2 and initializer[0][1] == "name":
            return is_async if initializer[1][2] == "=>" else None
        if not initializer or initializer[0][2] != "(":
            return None
        depth = 0
        for index, item in enumerate(initializer):
            if item[2] == "(":
                depth += 1
            elif item[2] == ")":
                depth -= 1
                if depth == 0:
                    if (
                        index + 1 < len(initializer)
                        and initializer[index + 1][2] == "=>"
                    ):
                        return is_async
                    return None
        return None

    def first_declared_binding(
        window: list[tuple[int, str, str]],
    ) -> tuple[int, str, str] | None:
        if not window:
            return None
        if window[0][1] == "name":
            return window[0]
        if window[0][2] not in {"{", "["}:
            return next((item for item in window if item[1] == "name"), None)

        stack: list[str] = []
        default_depths: set[int] = set()
        closing = {"{": "}", "[": "]"}
        for index, item in enumerate(window):
            value = item[2]
            if value in closing:
                stack.append(closing[value])
                continue
            if stack and value == stack[-1]:
                default_depths.discard(len(stack))
                stack.pop()
                if not stack:
                    break
                continue
            depth = len(stack)
            if value == "=":
                default_depths.add(depth)
                continue
            if value == ",":
                default_depths.discard(depth)
                continue
            if item[1] != "name" or depth in default_depths:
                continue
            next_value = window[index + 1][2] if index + 1 < len(window) else ""
            if next_value != ":":
                return item
        return None

    for index, (offset, token_type, value) in enumerate(significant):
        lowered = value.casefold()
        kind = _DECLARATION_KINDS.get(lowered)
        if kind and token_type == "keyword":
            for next_offset, next_type, next_value in significant[index + 1:index + 8]:
                if next_type == "name":
                    async_prefix = (
                        kind == "function_def"
                        and index > 0
                        and significant[index - 1][2].casefold() == "async"
                    )
                    add(
                        f"async {next_value}" if async_prefix else next_value,
                        next_offset,
                        "async_def" if async_prefix else kind,
                    )
                    break

        if lowered == "import" and token_type == "keyword":
            for next_offset, next_type, next_value in significant[index + 1:index + 18]:
                if next_value == ";":
                    break
                if next_type == "string":
                    add(next_value, next_offset, "import")
                    break

        if lowered == "require" and token_type == "name":
            for next_offset, next_type, next_value in significant[index + 1:index + 5]:
                if next_type == "string":
                    add(next_value, next_offset, "import")
                    break

        if lowered in {"const", "let", "var"} and token_type == "keyword":
            window = []
            for item in significant[index + 1:index + 18]:
                if item[2] == ";":
                    break
                window.append(item)
            declared = first_declared_binding(window)
            async_arrow = direct_arrow_initializer_async(window)
            if declared and async_arrow is not None:
                add(
                    f"async {declared[2]}" if async_arrow else declared[2],
                    declared[0],
                    "async_def" if async_arrow else "function_def",
                )
            elif declared:
                add(declared[2], declared[0], "variable")
    return found


def _token_concepts(source: str, file_rel: str, filename: str) -> list[dict]:
    try:
        lexer = get_lexer_for_filename(filename, source, stripnl=False)
    except ClassNotFound:
        return []
    starts = _line_starts(source)
    significant: list[tuple[int, Token, str]] = []
    for offset, token_type, value in lexer.get_tokens_unprocessed(source):
        if token_type in Text or token_type in Comment or not value.strip():
            continue
        significant.append((offset, token_type, value))

    found: list[dict] = []
    seen: set[tuple[str, int, str]] = set()

    def add(name: str, offset: int, kind: str) -> None:
        clean = name.strip().strip("'\"`")
        if not clean:
            return
        line = bisect_right(starts, offset)
        key = (clean, line, kind)
        if key in seen or len(found) >= _MAX_CONCEPTS_PER_FILE:
            return
        seen.add(key)
        found.append({"name": clean, "file": file_rel, "line": line, "kind": kind})

    suffix = Path(filename).suffix.casefold()
    for index, (offset, token_type, value) in enumerate(significant):
        lowered = value.casefold()
        kind = _DECLARATION_KINDS.get(lowered)
        if kind and token_type in Keyword:
            for next_offset, next_type, next_value in significant[index + 1:index + 8]:
                if next_type in Name:
                    async_prefix = (
                        kind == "function_def"
                        and index > 0
                        and significant[index - 1][2].casefold() == "async"
                    )
                    add(
                        f"async {next_value}" if async_prefix else next_value,
                        next_offset,
                        "async_def" if async_prefix else kind,
                    )
                    break

        if suffix in _JS_LIKE_EXTENSIONS and lowered == "import" and token_type in Keyword:
            for next_offset, next_type, next_value in significant[index + 1:index + 18]:
                if next_value == ";":
                    break
                if next_type in String:
                    add(next_value, next_offset, "import")
                    break

        if suffix in _JS_LIKE_EXTENSIONS and lowered == "require" and token_type in Name:
            for next_offset, next_type, next_value in significant[index + 1:index + 5]:
                if next_type in String:
                    add(next_value, next_offset, "import")
                    break

        if (
            suffix in _JS_LIKE_EXTENSIONS
            and lowered in {"const", "let", "var"}
            and token_type in Keyword
        ):
            window = []
            for item in significant[index + 1:index + 18]:
                if item[2] == ";":
                    break
                window.append(item)
            declared = next((item for item in window if item[1] in Name), None)
            if declared and any(item[2] == "=>" for item in window):
                async_arrow = any(item[2].casefold() == "async" for item in window)
                add(
                    f"async {declared[2]}" if async_arrow else declared[2],
                    declared[0],
                    "async_def" if async_arrow else "function_def",
                )
            elif declared:
                add(declared[2], declared[0], "variable")
    return found


def extract_from_source(source: str, file_rel: str) -> list[dict]:
    suffix = Path(file_rel).suffix.casefold()
    if suffix not in PROGRAMMING_CODE_EXTENSIONS:
        return []
    if suffix in {".py", ".pyi"}:
        try:
            tree = ast.parse(source, filename=file_rel)
        except SyntaxError as error:
            logger.debug("跳过文件 {}: {}", file_rel, error)
            return []
        visitor = _Visitor(file_rel)
        visitor.visit(tree)
        return visitor.found
    if suffix in _JS_LIKE_EXTENSIONS:
        return _js_like_concepts(source, file_rel)
    return _token_concepts(source, file_rel, Path(file_rel).name)


def extract_from_file(path: Path, project_root: Path) -> list[dict]:
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        logger.debug("跳过文件 {}: {}", path, e)
        return []
    rel = str(path.relative_to(project_root)).replace("\\", "/")
    return extract_from_source(source, rel)


def extract_all(
    files: list[Path],
    project_root: Path,
    *,
    stop_requested: Callable[[], bool] | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
) -> list[dict]:
    out: list[dict] = []
    total = len(files)
    progress_interval = max(1, total // 100)
    for index, f in enumerate(files, start=1):
        if stop_requested is not None and stop_requested():
            break
        out.extend(extract_from_file(f, project_root))
        if (
            progress_callback is not None
            and (index == total or index % progress_interval == 0)
        ):
            progress_callback(index, total)
    return out


def _evidence_source_priority(row: dict) -> int:
    """Prefer learner-facing source over test scaffolding and fixtures."""
    raw_path = str(row.get("file") or "").replace("\\", "/")
    path = Path(raw_path)
    parts = tuple(part.casefold() for part in path.parts)
    filename = path.name.casefold()
    if (
        any(part in _AUXILIARY_SOURCE_DIRECTORIES for part in parts)
        or filename.startswith("test_")
        or filename.endswith((
            "_test.py",
            ".test.js",
            ".test.jsx",
            ".test.ts",
            ".test.tsx",
            ".spec.js",
            ".spec.jsx",
            ".spec.ts",
            ".spec.tsx",
        ))
    ):
        return 2
    if not parts or len(parts) == 1 or parts[0] in _CORE_SOURCE_DIRECTORIES:
        return 0
    return 1


def _learning_group_rank(
    item: tuple[tuple[str, str], list[dict]],
) -> tuple[int, int, int, int, str]:
    (_kind, name), evidence = item
    source_priorities = [_evidence_source_priority(row) for row in evidence]
    best_source = min(source_priorities, default=2)
    primary_evidence = sum(priority == best_source for priority in source_priorities)
    return (
        best_source,
        -primary_evidence,
        -len(evidence),
        len(name),
        name.casefold(),
    )


def _weighted_learning_groups(
    items: list[tuple[tuple[str, str], list[dict]]],
    limit: int,
) -> list[tuple[tuple[str, str], list[dict]]]:
    """Select a balanced vocabulary instead of letting one syntax kind fill it."""
    if limit <= 0 or not items:
        return []
    by_kind: dict[str, deque[tuple[tuple[str, str], list[dict]]]] = {}
    grouped: dict[str, list[tuple[tuple[str, str], list[dict]]]] = defaultdict(list)
    for item in items:
        grouped[item[0][0]].append(item)
    for kind, kind_items in grouped.items():
        by_kind[kind] = deque(sorted(kind_items, key=_learning_group_rank))

    kind_order = sorted(
        by_kind,
        key=lambda kind: (_LEARNING_KIND_PRIORITY.get(kind, 9), kind),
    )
    selected: list[tuple[tuple[str, str], list[dict]]] = []
    while len(selected) < limit:
        progressed = False
        for kind in kind_order:
            queue = by_kind[kind]
            for _ in range(_LEARNING_KIND_WEIGHT.get(kind, 1)):
                if not queue or len(selected) >= limit:
                    break
                selected.append(queue.popleft())
                progressed = True
        if not progressed:
            break
    return selected


def select_learning_concepts(
    concepts: list[dict],
    *,
    max_concepts: int = _MAX_LEARNING_CONCEPTS,
    max_evidence_per_concept: int = _MAX_EVIDENCE_PER_CONCEPT,
    protected_names: set[str] | None = None,
) -> list[dict]:
    """Keep a bounded, evidence-backed concept index for very large repositories."""
    if max_concepts <= 0 or max_evidence_per_concept <= 0:
        return []
    grouped: dict[tuple[str, str], list[dict]] = {}
    for concept in concepts:
        name = str(concept.get("name") or "").strip()
        if not name:
            continue
        kind = str(concept.get("kind") or "").strip()
        grouped.setdefault((kind, name), []).append(concept)

    protected_name_set = {
        str(name).strip()
        for name in (protected_names or set())
        if str(name).strip()
    }
    protected = [
        item for item in grouped.items()
        if item[0][1] in protected_name_set
    ]
    protected_keys = {item[0] for item in protected}
    chosen = _weighted_learning_groups(protected, len(protected))
    remaining = max(0, max_concepts - len(chosen))
    primary = [
        item for item in grouped.items()
        if item[0] not in protected_keys
        and _learning_group_rank(item)[0] < 2
    ]
    auxiliary = [
        item for item in grouped.items()
        if item[0] not in protected_keys
        and _learning_group_rank(item)[0] >= 2
    ]
    chosen.extend(_weighted_learning_groups(primary, remaining))
    remaining = max(0, max_concepts - len(chosen))
    if remaining:
        chosen.extend(
            _weighted_learning_groups(
                auxiliary,
                remaining,
            )
        )

    selected: list[dict] = []
    for _key, evidence in chosen:
        selected.extend(
            sorted(
                evidence,
                key=lambda row: (
                    _evidence_source_priority(row),
                    str(row.get("file") or "").casefold(),
                    int(row.get("line") or 0),
                ),
            )[:max_evidence_per_concept]
        )
    return selected
