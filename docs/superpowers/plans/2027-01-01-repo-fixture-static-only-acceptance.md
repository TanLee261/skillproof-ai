# Kiểm thử repo fixtures, locator, scope và static-only Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bổ sung acceptance tests chứng minh repository fixtures được pin/provenance đúng, locator truy vết được, scope được cách ly và pipeline không thực thi repository.

**Architecture:** Mở rộng pytest bằng các module acceptance độc lập, tái sử dụng `test_repo_static.fixture`, `persist_repo_snapshot`, `read_repo_file` và secret-review gate hiện có. Không tạo runtime service mới; chỉ sửa production nếu một acceptance test chứng minh bug thật.

**Tech Stack:** Python 3, pytest, FastAPI/SQLAlchemy test helpers, PostgreSQL disposable, local manifest fixtures.

**Spec:** `docs/superpowers/specs/2027-01-01-repo-fixture-static-only-acceptance-design.md`

## Global Constraints

- Không sửa scanner để đạt test khi behavior hiện tại đã đúng.
- Không chạy code repository để xác nhận kết quả.
- Không benchmark performance, embedding, hybrid retrieval hoặc UI.
- Không thêm dependency fuzz/property testing.
- Không tải repository/network trong test.
- Roadmap checkbox chỉ đánh dấu hoàn thành sau full verification.

## Review Focus

- Manifest trỏ tới symlink, traversal hoặc file ngoài project root phải fail closed — test trong Task 1.
- Inventory digest đúng nhưng file bytes/line endings bị thay đổi phải không tạo locator/chunk sai — test trong Task 1.
- Snapshot cùng commit/inventory giữa hai profile phải tạo identity/scope riêng, không đọc chéo — test trong Task 2.
- Secret review đúng snapshot nhưng sai profile hoặc deleting scope phải không cấp chunk — test trong Task 2.
- Repository chứa text có side effect hoặc import-like content không được execute/import/network/subprocess — test trong Task 3.

---

### Task 1: Acceptance tests cho fixture provenance và locator

**Files:**
- Create: `backend/tests/test_repo_fixture_acceptance.py`
- Modify: `backend/tests/test_repo_static.py` only if a minimal shared fixture helper is required

**Interfaces:**
- Consumes: manifest `data/manifests/phase3-repo-fixtures-v1.json`, `scan_pinned_repo`, `scan_verified_repo`, `Fact`, `CodeChunk`.
- Produces: deterministic fixture/provenance and locator acceptance tests; không tạo production interface mới.

- [x] **Step 1: Write acceptance tests**

  Add tests that:
  - load the manifest and select the pinned `karpathy/micrograd` dev fixture and one config/dependency fixture;
  - assert repository name, 40-character commit SHA, 64-character inventory SHA, snapshot/inventory paths under the repository root, regular non-symlink paths, and inventory digest equality;
  - run `scan_pinned_repo` on micrograd and assert a `Value.backward` class/function locator has the pinned commit, relative POSIX path `micrograd/engine.py`, valid line range `54..70`, and exact source text;
  - run the config/dependency fixture and assert dependency facts retain path/line/commit locator and unsupported files produce `source_state="incomplete"` rather than fabricated code chunks;
  - parameterize traversal, absolute path and symlink manifest variants and assert `RepoScanError.code == "invalid_metadata"`.

- [x] **Step 2: Run the new acceptance tests**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_fixture_acceptance.py -q
  ```

  Expected: PASS against the provisioned local fixture; if a test exposes a real production defect, stop and record the finding before changing production code.

- [x] **Step 3: Run existing static parser tests**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static.py backend/tests/test_repo_static_parsers.py backend/tests/test_repo_static_chunks.py -q
  ```

  Expected: PASS with no fixture mutation or network access.

- [x] **Step 4: Commit**

  ```sh
  git add backend/tests/test_repo_fixture_acceptance.py
  git commit -m "test(phase3): accept pinned repo fixtures and locators"
  ```

### Task 2: Acceptance tests for profile scope and review gate

**Files:**
- Create: `backend/tests/test_repo_scope_acceptance.py`
- Reuse: `backend/tests/test_repo_snapshots.py`, `backend/tests/test_repo_secret_reviews.py` helpers without modifying their existing contract

**Interfaces:**
- Consumes: `persist_repo_snapshot`, `read_repo_file`, `review_repo_secrets`, `get_indexable_repo_chunks`, `RepoSnapshot`, `SourceDocument`, `RepoCodeChunk`, `RepoSecretReview`.
- Produces: disposable-PostgreSQL proof of scope isolation, retry identity and review-gated access.

- [x] **Step 1: Write scope acceptance tests**

  Add tests that:
  - create profiles A and B and persist the same local pinned fixture for both;
  - assert different snapshot IDs/storage prefixes, all repository/source/chunk rows carry the owning scope, and replay in A returns A’s same snapshot ID;
  - assert profile B cannot call `read_repo_file` for A’s snapshot and cannot reuse A’s snapshot identity through `get_indexable_repo_chunks`;
  - create a complete review for A, assert A receives only accepted chunks, and assert B cannot use A’s `review_id`;
  - move A’s scope to `deleting` and assert read/review gate operations fail closed;
  - mutate inventory/file bytes after the first snapshot and assert the old snapshot bytes/locator remain unchanged while a changed inventory creates a new snapshot.

- [x] **Step 2: Run focused scope tests**

  Run with `SKILLPROOF_TEST_ADMIN_URL` configured:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_scope_acceptance.py -q
  ```

  Expected: PASS; no cross-profile source, raw chunk or accepted review result is returned.

- [x] **Step 3: Run existing snapshot/review regression tests**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_snapshots.py backend/tests/test_repo_secret_reviews.py backend/tests/test_repo_secret_schema.py -q
  ```

  Expected: PASS with PostgreSQL disposable database and provisioned local detector.

- [x] **Step 4: Commit**

  ```sh
  git add backend/tests/test_repo_scope_acceptance.py
  git commit -m "test(phase3): accept repository scope and review isolation"
  ```

### Task 3: Acceptance tests for static-only behavior and roadmap completion

**Files:**
- Create: `backend/tests/test_repo_static_only_acceptance.py`
- Modify: `backend/README.md`
- Modify: `docs/project_plan.md`

**Interfaces:**
- Consumes: `scan_pinned_repo`, `scan_verified_repo`, `persist_repo_snapshot`.
- Produces: explicit static-only regression guard and documented acceptance command.

- [x] **Step 1: Write static-only tests**

  Add tests that:
  - build a local fixture containing Python text with an import statement, a shell-looking string and a sentinel side-effect file;
  - monkeypatch `subprocess.run`, `subprocess.Popen`, `os.system`, `os.popen`, `os.exec*`, and `socket.socket` to raise a test failure if called;
  - scan and persist the fixture and assert facts/chunks are produced from parsed bytes, the sentinel side effect is absent, and no subprocess/network boundary was invoked;
  - monkeypatch an import hook for the fixture module name and assert scanning never imports repository modules;
  - assert the pipeline never requires a Git clone or remote URL and uses only the supplied `project_root`, inventory and pinned snapshot.

- [x] **Step 2: Run static-only tests to verify the guard**

  Run:

  ```sh
  PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_static_only_acceptance.py -q
  ```

  Expected: PASS; any accidental execution, import or network call fails the test immediately.

- [x] **Step 3: Update documentation and roadmap**

  Add the acceptance commands and guarantees to `backend/README.md`. Mark
  `Kiểm thử repo fixtures, locator, scope và static-only` as complete in
  `docs/project_plan.md` only after all focused and full tests pass. Do not
  change unrelated roadmap checkboxes.

- [x] **Step 4: Run full verification**

  Run:

  ```sh
  git diff --check
  set -a; source .env; set +a
  export SKILLPROOF_TEST_ADMIN_URL="$(backend/.venv/bin/python -c 'import os; from sqlalchemy.engine import URL; print(URL.create("postgresql+psycopg", username=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"], host="127.0.0.1", port=int(os.environ["POSTGRES_PORT"]), database="postgres").render_as_string(hide_password=False))')"
  PYTHONPATH=backend:evaluation backend/.venv/bin/python -m pytest backend/tests evaluation/tests -q
  ```

  Expected: all backend/evaluation tests pass with no new dependency or
  migration.

- [x] **Step 5: Commit**

  ```sh
  git add backend/tests/test_repo_static_only_acceptance.py backend/README.md docs/project_plan.md
  git commit -m "test(phase3): prove repository static-only acceptance"
  ```

