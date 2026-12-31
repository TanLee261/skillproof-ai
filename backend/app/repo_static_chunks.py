"""Pure AST extraction of reviewable function/class source chunks."""

import ast
import re

from .repo_static_types import CodeChunk


def extract_python_chunks(
    path: str, content: bytes, commit_sha: str,
) -> tuple[CodeChunk, ...]:
    """Extract source spans from already verified, valid UTF-8 Python bytes."""
    source = content.decode("utf-8")
    # str.splitlines also splits vertical tabs/form feeds inside literals,
    # whereas AST line numbers count only CR/LF source line boundaries.
    lines = [
        match.group()
        for match in re.finditer(r"[^\r\n]*(?:\r\n|\r|\n|$)", source)
        if match.group()
    ]
    tree = ast.parse(source)
    chunks: list[CodeChunk] = []

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.scope: list[str] = []

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            self._add(node, "class")

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._add(node, "function")

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self._add(node, "function")

        def _add(
            self,
            node: ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
            kind: str,
        ) -> None:
            start = min((node.lineno, *(d.lineno for d in node.decorator_list)))
            end = node.end_lineno
            chunks.append(CodeChunk(
                kind=kind,
                name=".".join((*self.scope, node.name)),
                text="".join(lines[start - 1:end]),
                path=path,
                line_start=start,
                line_end=end,
                commit_sha=commit_sha,
            ))
            self.scope.append(node.name)
            self.generic_visit(node)
            self.scope.pop()

    Visitor().visit(tree)
    return tuple(chunks)
