"""Python AST + Pygments token stream → 多语言代码概念提取。

输出格式：[{"name": str, "file": str, "line": int, "kind": str}]
kind: import / variable / async_def / function_def / class_def / interface_def /
decorator / context_mgr / call
"""
from __future__ import annotations

import ast
from bisect import bisect_right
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
_MAX_CONCEPTS_PER_FILE = 240
_MAX_LEARNING_CONCEPTS = 800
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


def _line_starts(source: str) -> list[int]:
    starts = [0]
    starts.extend(index + 1 for index, char in enumerate(source) if char == "\n")
    return starts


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


def select_learning_concepts(
    concepts: list[dict],
    *,
    max_concepts: int = _MAX_LEARNING_CONCEPTS,
    max_evidence_per_concept: int = _MAX_EVIDENCE_PER_CONCEPT,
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

    def rank(
        item: tuple[tuple[str, str], list[dict]],
    ) -> tuple[int, int, int, str]:
        (kind, name), evidence = item
        kind_rank = min(
            (
                _LEARNING_KIND_PRIORITY.get(
                    str(row.get("kind") or kind),
                    9,
                )
                for row in evidence
            ),
            default=9,
        )
        return (kind_rank, -len(evidence), len(name), name.casefold())

    ranked = sorted(grouped.items(), key=rank)
    reserved: list[tuple[tuple[str, str], list[dict]]] = []
    reserved_keys: set[tuple[str, str]] = set()
    represented_kinds: set[str] = set()
    for item in ranked:
        key = item[0]
        kind = key[0]
        if kind in represented_kinds:
            continue
        reserved.append(item)
        reserved_keys.add(key)
        represented_kinds.add(kind)
        if len(reserved) >= max_concepts:
            break
    chosen = list(reserved)
    for item in ranked:
        if len(chosen) >= max_concepts:
            break
        if item[0] not in reserved_keys:
            chosen.append(item)

    selected: list[dict] = []
    for _key, evidence in chosen:
        selected.extend(evidence[:max_evidence_per_concept])
    return selected
