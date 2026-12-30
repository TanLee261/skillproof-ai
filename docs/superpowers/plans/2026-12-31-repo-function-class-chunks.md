# Repository Function/Class Chunks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Return reviewable Python function/class chunks with exact source text and file/line/commit locators from checksummed pinned repository fixtures.

**Architecture:** A pure AST chunk extractor operates on bytes already verified by the existing `scan_pinned_repo` reader. The reader adds chunks to its in-memory `ScanResult`; existing facts and issues remain unchanged.

**Tech Stack:** Python 3.11+ standard library `ast`, existing backend pytest.

**Spec:** `docs/superpowers/specs/2026-12-31-repo-function-class-chunks-design.md`

## Global Constraints

- Work only on `feat/phase3-repo-function-chunks`, branched from `e3f5fcc`; preserve all unrelated dirty work. Stage/commit only this task, push this branch (no PR/merge).
- Reuse verified `.py` bytes after inventory/file SHA-256 checks; never open an unverified file via chunker. No repo import/execution/network, no new dependency.
- Chunk raw source text stays local/in memory and must not be logged, indexed or sent to a cloud service before a separate secret exclusion step. No DB, job, API, embedding or E-level change.
- Locators are 1-based inclusive, include decorator lines, keep original newline characters, and identify the exact pinned commit; overlapping class/method chunks are expected.

## Review Focus

- Decorated async function/class and nested function: correct qualified name, original text and inclusive line span (Task 1).
- CRLF, Unicode, same-line function: exact text from the original file and no fabricated trailing newline (Task 1).
- Changed, excluded, symlink, malformed and oversized files: no chunks, existing issue/incomplete behavior remains (Task 2).
- No new code path fetches/reads source except existing verified scanner; no raw text appears in logs/results except `CodeChunk.text` (Task 2).
- Existing `ScanResult` consumer tests remain green after adding `chunks`; config-only files produce no chunks (Task 2).

---

### Task 1: Pure Python chunk extractor

**Files:** Create `backend/app/repo_static_chunks.py`; modify `backend/app/repo_static_types.py`; create `backend/tests/test_repo_static_chunks.py`.

**Interfaces:** `CodeChunk(kind: Literal["class", "function"], name: str, text: str, path: str, line_start: int, line_end: int, commit_sha: str)` is frozen. `extract_python_chunks(path: str, content: bytes, commit_sha: str) -> tuple[CodeChunk, ...]` accepts verified UTF-8 Python bytes (caller has already rejected syntax errors); uses AST nodes and `splitlines(keepends=True)` to preserve bytes/newlines when decoding; no file I/O.

- [x] **Step 1: Write tests** for class/method/nested/async/decorator text and locators, CRLF/Unicode, one-line definition, deterministic order and no definitions.
- [x] **Step 2: Run RED:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static_chunks.py -q`; expected missing extractor/type.
- [x] **Step 3: Implement** `CodeChunk` and `extract_python_chunks`, emitting preorder AST function/class nodes with qualified names; start line is min of node and decorators, end line is AST end_lineno; slice original decoded lines inclusive.
- [x] **Step 4: Run GREEN:** same focused command; expected PASS.

### Task 2: Integrate with pinned scanner and verify

**Files:** Modify `backend/app/repo_static.py`, `backend/app/repo_static_types.py`, `backend/tests/test_repo_static.py`, `backend/README.md`, `docs/project_plan.md`.

**Interfaces:** Extend `ScanResult` with `chunks: tuple[CodeChunk, ...] = ()`. `scan_pinned_repo(repository, *, project_root)` appends chunks only after file hash/size/path verification and `parse_python` reports no issue; keep config facts and issues intact. No new public read API.

- [x] **Step 1: Write scanner tests** on dev `micrograd` to match `Value.backward` at `micrograd/engine.py:54–70` and source text at those lines; synthetic test for tampered file, excluded secret, symlink and invalid Python; config-only file has no chunks.
- [x] **Step 2: Run RED:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static.py -q`; expected missing `chunks`/integration.
- [x] **Step 3: Implement** scanner collection on already verified Python bytes, preserving `issues`/`source_state`, no extra file reads.
- [x] **Step 4: Run GREEN:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static.py backend/tests/test_repo_static_chunks.py backend/tests/test_repo_static_parsers.py -q`; expected PASS.
- [x] **Step 5: Verify and document:** run full backend tests with disposable DB, `git diff --check`; update only matching README section and checkbox `Chunk theo function/class và lưu file/line/commit locator` once verified. Stage explicit file paths, inspect staged diff, commit `feat(phase3): add pinned repository function chunks`, push `feat/phase3-repo-function-chunks`; verify remote HEAD matches local. Do not stage or touch unrelated work.
