"""Extract inspectable Python AST facts without importing repository code."""

import ast

from .repo_static_types import Fact, ScanIssue


def parse_python(
    path: str, content: bytes, commit_sha: str,
) -> tuple[tuple[Fact, ...], tuple[ScanIssue, ...]]:
    try:
        tree = ast.parse(content.decode("utf-8"))
    except (UnicodeError, SyntaxError, ValueError):
        return (), (ScanIssue(path, "invalid_python"),)

    facts: list[Fact] = []

    class Facts(ast.NodeVisitor):
        def __init__(self):
            self.scope: list[str] = []

        def add(self, kind: str, name: str, node: ast.AST):
            facts.append(Fact(
                kind, name, path, node.lineno, node.end_lineno, commit_sha,
            ))

        def visit_Import(self, node: ast.Import):
            for alias in node.names:
                self.add("import", alias.name, node)

        def visit_ImportFrom(self, node: ast.ImportFrom):
            if node.module:
                self.add("import", "." * node.level + node.module, node)

        def visit_ClassDef(self, node: ast.ClassDef):
            self._definition(node)

        def visit_FunctionDef(self, node: ast.FunctionDef):
            self._definition(node)

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
            self._definition(node)

        def _definition(self, node):
            self.add("definition", ".".join((*self.scope, node.name)), node)
            self.scope.append(node.name)
            self.generic_visit(node)
            self.scope.pop()

    Facts().visit(tree)
    return tuple(facts), ()
