# PDF Text Extraction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extract readable CV PDF text per page, with page locators, from private profile-scoped sources without persisting the result.

**Architecture:** A focused synchronous service loads a `source_documents` CV PDF by profile/source ID, checks active scope, resolves its server-owned storage key within `data/private`, checks the original checksum, and returns immutable per-page values in memory. No API, DB schema, worker, or source revision changes.

**Tech Stack:** Python 3.13, SQLAlchemy, PyMuPDF, pytest, PostgreSQL integration tests.

**Spec:** `docs/superpowers/specs/2026-12-30-pdf-text-extraction-design.md`

## Global Constraints

- Do not add/install PyMuPDF until its AGPL/commercial license obligations are reviewed and the project owner confirms a compliant usage path; this design approval is **not** license approval. No change to the project's undecided `LICENSE`.
- Only read active profile-owned `cv` sources with `content_mode=file` and `access_state=available`; never accept a caller-provided path or cross-scope ID.
- Keep PDF bytes, row, SHA-256, and storage key unchanged. No OCR, tables-as-rows, skills, persistence, API, or migration.
- One-based page locator; text-bearing pages return their own text, empty/image-only pages retain their page locator with empty text; zero text across all pages is a distinct no-readable-text result.
- Proposed bounds for approval: reject PDFs over **100 pages** and stop accumulating extracted text above **2 MiB UTF-8**. A strict wall-clock timeout cannot safely interrupt a synchronous native parser in-process; it requires a later isolated worker/process, not a timer inside this service.
- Errors are stable and do not include PDF content, paths, parser exceptions, or credentials. Synthetic test PDFs only.

## Review Focus

- A forged `storage_key` with `../` or an absolute path must be rejected before reading.
- A file whose bytes no longer match `content_sha256` must be rejected, not silently analyzed.
- A corrupt, zero-page, or encrypted PDF must fail safely without parser/path disclosure.
- A 101-page or >2 MiB extracted text PDF must stop with a bounded, safe error.
- A different, missing, blocked, or deleting profile/source must not read another owner's file.

## File Responsibilities

- Create `backend/app/pdf_text_extraction.py`: immutable result types, safe error and service reading/validating/extracting PDF.
- Create `backend/tests/test_pdf_text_extraction.py`: synthetic PDF fixtures, pure behavior and profile/storage boundary tests.
- Modify `backend/requirements.txt`: exact PyMuPDF version only after license gate.
- Modify `data/README.md`: internal usage, page locators, no OCR, licensing and bounds.
- Modify `docs/project_plan.md`: change only the PDF extraction checkbox after actual verification.

---

### Task 1: License gate and extracted-page behavior

**Files:**
- Create: `backend/app/pdf_text_extraction.py`
- Test: `backend/tests/test_pdf_text_extraction.py`
- Modify: `backend/requirements.txt`

**Interfaces:**
- Produces: `PdfPageText(page: int, text: str)` and `PdfTextResult(source_id: UUID, pages: tuple[PdfPageText, ...], has_readable_text: bool)` as immutable dataclasses.
- Produces: `PdfExtractionError(ValueError)` with safe, fixed messages.
- Produces: `_extract_pdf_pages(pdf_bytes: bytes, source_id: UUID) -> PdfTextResult` (internal parsing helper).

- [x] **Step 1: Check license gate.** Review current [PyMuPDF license](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) and the project's intended distribution/deployment with owner; record the chosen compliant path in the plan. Stop without installing if unresolved.
- [x] **Step 2: Pin a PyMuPDF version compatible with project Python/macOS ARM64 in `backend/requirements.txt`, install in project venv, verify `pip check`.** Do not change project-wide license.
- [x] **Step 3: Write helper tests** using PDFs created at runtime by PyMuPDF: 2 pages with distinct text, an empty page, image-only/no-text pages, corrupt `%PDF-` bytes, encrypted document, 101 pages, >2 MiB decoded text, and unchanged PDF bytes. Assert one-based page locators, empty text preservation, safe failures, and absence of OCR.
- [x] **Step 4: Run `backend/.venv/bin/python -m pytest backend/tests/test_pdf_text_extraction.py -q`** to confirm behavior tests fail before implementation.
- [x] **Step 5: Implement result types and `_extract_pdf_pages` in `backend/app/pdf_text_extraction.py`.** Parse PDF read-only with `pymupdf.open(stream=..., filetype="pdf")`; check `is_encrypted`, page count before iteration, extract each page with `get_text("text", sort=True)`; enforce encoded output cap incrementally; never include caught exception string in user-visible error.
- [x] **Step 6: Rerun focused tests** until they pass.

### Task 2: Profile scope, private storage and verification

**Files:**
- Modify: `backend/app/pdf_text_extraction.py`
- Test: `backend/tests/test_pdf_text_extraction.py`
- Modify: `data/README.md`
- Modify: `docs/project_plan.md`

**Interfaces:**
- Consumes: `_extract_pdf_pages(pdf_bytes, source_id) -> PdfTextResult` from Task 1.
- Produces: `extract_cv_pdf_text(session: Session, profile_id: UUID, source_id: UUID) -> PdfTextResult`, the only public service entry point.

- [x] **Step 1: Add failing integration tests** using the existing disposable `migrated` fixture: a real active profile and stored PDF succeed; unknown/other/deleting profile, wrong source kind/content mode, blocked source, missing file, traversal/symlink/absolute key, and checksum mismatch fail safely without reading content outside the scope. Assert DB row and file unchanged.
- [x] **Step 2: Run focused DB tests** with `SKILLPROOF_TEST_ADMIN_URL` set from `.env` via `URL.create(...).render_as_string(hide_password=False)` without printing it; verify RED.
- [x] **Step 3: Implement only server-side storage lookup and guards.** Query source joined to active profile scope; require key under `scopes/{scope_id}/documents/`, non-symlink resolved path within configured private root, expected suffix `.pdf`; read at most 10 MiB + 1 byte and verify SHA-256 before parsing. Reuse `PRIVATE_STORAGE_ROOT` from `app.document_inputs` so tests and storage stay aligned. Never log text/path/parser exceptions.
- [x] **Step 4: Rerun focused tests and whole backend suite** with disposable PostgreSQL DB; confirm no skips/errors from DB fixtures, and run `backend/.venv/bin/python -m pip check`.
- [x] **Step 5: Document internal service contract in `data/README.md`; check `git diff --check` and inspect modified paths for private data.** Only if all required checks succeed, mark the single extraction checkbox `[x]` in `docs/project_plan.md` without adding roadmap prose.

## Self-review

- Coverage: license gate, in-memory text/locator, active profile lookup, immutable source, corruption/encryption/empty, no OCR, bounded pages/output, safe storage and errors, tests/docs/roadmap are assigned above.
- The proposed page/output bounds and deferred hard timeout are new implementation calls for owner approval; they do not weaken the existing 10 MiB PDF input bound.
- The unit tests can run without a DB; integration tests rely on the repository's disposable database fixture. Do not commit or modify local `.env`, containers outside this project, or user data.

## License gate record

The owner intends to serve web users or release source and confirmed willingness to follow the AGPL route and provide corresponding source to web users. See the [PyMuPDF license statement](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) and [AGPL section 13](https://www.gnu.org/licenses/agpl-3.0.en.html#section13). No project license is selected by this plan, and compliance for a future deployment/distribution must be reviewed before release.
