"""AST → 概念提取。

输出格式：[{"name": str, "file": str, "line": int, "kind": str}]
kind: import / async_def / class_def / decorator / context_mgr / call
"""
from __future__ import annotations

import ast
from pathlib import Path

from loguru import logger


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


def extract_from_file(path: Path, project_root: Path) -> list[dict]:
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(path))
    except (SyntaxError, OSError) as e:
        logger.debug("跳过文件 {}: {}", path, e)
        return []
    rel = str(path.relative_to(project_root)).replace("\\", "/")
    visitor = _Visitor(rel)
    visitor.visit(tree)
    return visitor.found


def extract_all(files: list[Path], project_root: Path) -> list[dict]:
    out: list[dict] = []
    for f in files:
        out.extend(extract_from_file(f, project_root))
    return out
