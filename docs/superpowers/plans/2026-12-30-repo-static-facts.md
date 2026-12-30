# Pinned Repository Static Facts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read bounded, traceable Python AST/dependency/configuration facts from a licensed local repository fixture pinned to a commit.

**Architecture:** A read-only scanner verifies the manifest inventory and each selected file's SHA-256 before passing bytes to format-specific parsers. Parsers emit facts with commit/path/1-based line locators plus issues; no repo import, execution, network, persistence, evidence grading or source download.

**Tech Stack:** Python 3.11+ standard library (`ast`, `tomllib`, `configparser`, `hashlib`, `pathlib`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-30-repo-static-facts-design.md`

## Global Constraints

- Only the selected local snapshot from `data/manifests/phase3-repo-fixtures-v1.json`; verify inventory hash and file hashes, regular files only, no symlinks or absolute/`..` paths. A 40-hex commit is mandatory.
- Limits: at most 5,000 selected files (the largest existing fixture has 3,228), maximum 1,000,000 bytes per file; no repository code execution/import/installation or network requests; no private data exposure.
- Only `.py`, `pyproject.toml`, `setup.cfg`/INI, `requirements*.txt` are parsed; YAML is explicitly marked unsupported. Never claim completeness for unreadable, malformed, altered or unsupported selected source.
- Return no raw configuration values or dependency lines containing URLs/tokens; package name and safe section/key only. No E-level, chunk, DB, API, job, UI, index or source download.
- Current checkout contains unrelated uncommitted work: do not overwrite it. No commits or push without a separate user request.

## File Map

- `backend/app/repo_static_types.py`: typed fact/issue/result shared without circular imports.
- `backend/app/repo_static.py`: trusted fixture inventory/file scanning; coordinates format parsers.
- `backend/app/repo_static_python.py`: AST-only Python facts.
- `backend/app/repo_static_config.py`: bounded declarative dependency/config key facts.
- `backend/tests/test_repo_static.py`: fixture integration, boundaries and manifest integrity.
- `backend/tests/test_repo_static_parsers.py`: synthetic AST/config/dependency cases and failure behavior.
- `backend/README.md` and `docs/project_plan.md`: scoped contract and roadmap checkbox after verification.

## Review Focus

- Tampered inventory or file: no trusted fact from altered bytes; report failure/incomplete rather than absence of evidence (Task 1).
- Symlink/path traversal in inventory, snapshot or inventory path: never read outside project/snapshot, even if target checksum matches (Task 1).
- Python file with syntax error after another valid file: preserve good facts, record incomplete scope (Task 2).
- Multiline TOML dependency or ambiguous line locator: don't fabricate line numbers; emit issue when no certain locator (Task 3).
- YAML, URL/editable/nested requirements: avoid executing/reading/include-following or revealing tokens; mark unsupported/incomplete (Task 3).

---

### Task 1: Verified local snapshot scanner

**Files:** Create `backend/app/repo_static_types.py`, `backend/app/repo_static.py`; test `backend/tests/test_repo_static.py`.

**Interfaces:** `scan_pinned_repo(repository: Mapping[str, object], *, project_root: Path) -> ScanResult` takes one entry from the pinned manifest. `ScanResult(repository: str, commit_sha: str, facts: tuple[Fact, ...], issues: tuple[ScanIssue, ...], scanned_paths: tuple[str, ...], source_state: Literal["complete", "incomplete"])`; `Fact(kind: str, name: str, path: str, line_start: int, line_end: int, commit_sha: str)`; `ScanIssue(path: str, code: str)`; invalid metadata/inventory raises `RepoScanError(code)` without upstream text. Parsers in Tasks 2–3 consume `(path: str, content: bytes, commit_sha: str)` and return facts/issues; until available, task 1 only implements safe selection/verification.

- [ ] **Step 1: Write failing tests** in `test_repo_static.py`: synthetic manifest entry + inventory, hash-valid `.py`, tampered inventory, altered `.py`, `../outside.py`, absolute path, symlink to outside, snapshot/inventory path escaping project root, oversized file and unsupported YAML; assert no unsafe reads/facts and correct incomplete status.
- [ ] **Step 2: Run RED:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static.py -q`; expected import failure or missing scanner.
- [ ] **Step 3: Implement** `scan_pinned_repo` and types, inventory checksum, safe regular-file read and deterministic traversal; paths and byte bounds before parsing. No `rglob` over untrusted directories.
- [ ] **Step 4: Run GREEN:** same command; expected PASS. Check malformed metadata fails closed.

### Task 2: Python AST facts

**Files:** Create `backend/app/repo_static_python.py`; test `backend/tests/test_repo_static_parsers.py`; modify scanner to call parser for `.py`.

**Interfaces:** `parse_python(path: str, content: bytes, commit_sha: str) -> tuple[tuple[Fact, ...], tuple[ScanIssue, ...]]` using `ast.parse`; emit `import` and `definition` facts with AST line spans; nested methods/classes have qualified names. Import shared types from `repo_static_types.py`.

- [ ] **Step 1: Write failing tests** for import/module, function/class/nested method lines, Python source containing side-effect statements not executed, syntax error, non-UTF8 source and integration with one good plus one bad file.
- [ ] **Step 2: Run RED:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static_parsers.py -q`; expected missing parser/failing assertions.
- [ ] **Step 3: Implement** AST parser and scanner dispatch; parse without importing files, keep module and line locators, issue on malformed source.
- [ ] **Step 4: Run GREEN:** focused parser + scanner tests pass.

### Task 3: Dependency and config key facts

**Files:** Create `backend/app/repo_static_config.py`; modify `backend/app/repo_static.py`; extend `backend/tests/test_repo_static_parsers.py` and `backend/tests/test_repo_static.py`.

**Interfaces:** `parse_declarations(path: str, content: bytes, commit_sha: str) -> tuple[tuple[Fact, ...], tuple[ScanIssue, ...]]`; returns `dependency` facts (`name` is normalized package name) and `config_key` facts (`name` is section/key, not value). Supported fields: `[project] dependencies`, `[project.optional-dependencies]`, `[tool.poetry.dependencies]` in `pyproject.toml`; `[options] install_requires` and `[options.extras_require]` in `setup.cfg`; direct names from `requirements*.txt`. `config_key` locator must match source key line; safe incomplete issue if not attributable.

- [ ] **Step 1: Write failing tests** for `pudo/dataset` fixture `sqlalchemy` declaration; synthetic TOML dependencies/optional, CFG multiline install/extras, requirements comment/direct entries, safe key locators. Add malformed TOML/INI, unlocatable multiline, YAML and `-r`, `-e`, URL with token assertions (no raw token in result).
- [ ] **Step 2: Run RED:** focused parser test; expected missing parser/failing assertions.
- [ ] **Step 3: Implement** `tomllib`/`configparser` validity checks and source locator mapping; accept only safe package names, never follow requirements includes; scanner dispatches known formats, records unsupported config formats.
- [ ] **Step 4: Run GREEN:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static.py backend/tests/test_repo_static_parsers.py -q`; expected PASS.

### Task 4: Scope documentation and verification

**Files:** Modify `backend/README.md`, `docs/project_plan.md`; optionally mark steps in this plan.

- [ ] **Step 1: Verify** integration on dev fixture `micrograd` and `pudo/dataset`; assert pinned SHA, actual path/line and scoped `source_state`; do not modify pilot labels or test split.
- [ ] **Step 2: Run backend suite** with project's disposable DB test setup (if available) and `git diff --check`; report any unrelated failure accurately. Targeted tests must pass.
- [ ] **Step 3: Document** public API of local scanner, format/partial limitations in `backend/README.md`; tick only `Phân tích Python AST, dependency và cấu hình` in `docs/project_plan.md` after verification. Do not claim a complete repo pipeline.

## Handoff

Design approved for local snapshot analysis. Ask owner to confirm this plan before implementing. Execute inline on current checkout if approved; do not create worktree/commit/push without an explicit request.
