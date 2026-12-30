"""Value types shared by read-only repository parsers."""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Fact:
    kind: str
    name: str
    path: str
    line_start: int
    line_end: int
    commit_sha: str


@dataclass(frozen=True)
class CodeChunk:
    kind: Literal["function", "class"]
    name: str
    text: str
    path: str
    line_start: int
    line_end: int
    commit_sha: str


@dataclass(frozen=True)
class ScanIssue:
    path: str
    code: str


@dataclass(frozen=True)
class ScanResult:
    repository: str
    commit_sha: str
    facts: tuple[Fact, ...]
    issues: tuple[ScanIssue, ...]
    scanned_paths: tuple[str, ...]
    source_state: Literal["complete", "incomplete"]
    chunks: tuple[CodeChunk, ...] = ()


class RepoScanError(ValueError):
    """Safe error for invalid manifest metadata or inventory."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)
