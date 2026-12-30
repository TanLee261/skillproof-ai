# SDD ledger — plan: docs/superpowers/plans/2026-12-26-project-workflow.md

- Pre-flight: Task 1 supplies real integration paths and CLI version to Task 2.
- Ruling: Work in-place on `chore/project-workflow`: repository has no HEAD and
  all user files are untracked; a worktree would require an unauthorized initial
  commit. Cost: no directory isolation; no existing files will be overwritten.
- Ruling: Use this ledger rather than commit-range helper scripts, which require
  a HEAD; preserve all changes without committing as required by the approved plan.
- Task 1: Python 3.13.5; installed official PyPI `specify-cli==1.5.1` in
  `.specify/.venv`; staged init succeeded with events disabled.
- Ruling: Keep upstream generated commands unchanged, including unused technical
  commands; AGENTS.md explicitly disables their use in this project's hybrid
  workflow. Cost: command menu still shows unused entries, but upgrades stay safe.
- Verification scope: documentation/configuration and generated upstream files;
  no production behavior added, no backend/frontend test suite exists yet.
- Task 1: complete — `specify version` exit 0: 1.5.1; integration status:
  opencode installed/default, missing/invalid/unchecked = 0; expected warning
  for intentionally extended `.specify/.gitignore`.
- Task 2 verification: Python check exit 0: local Markdown links, scaffold JSON,
  `bash -n` for shell scripts, venv ignored, 9 unmodified upstream commands,
  constitution placeholders resolved. Final independent review pending.
- Final independent review: one Important finding — upstream checklist
  prerequisites demand plan.md, incompatible with the hybrid workflow.
- Final: fixed checklist blocker — custom project.requirements-checklist
  command with read-only requirements_context.py; spec-only fixture RED→GREEN,
  unittest suite 2/2. Missing/empty spec rejected; upstream commands unchanged.
- Ruling: Use installed checklist template directly for this narrowly scoped
  local adapter, not the upstream prerequisite/template-composition stack.
  Cost: future presets need explicit adapter review; none are installed.
- Final: no remaining Critical/Important findings after verified fix.
- Task 2: complete — links/JSON/Bash checks exit 0; final unittest suite
  2/2 passed. Roadmap changed only the completed task line.
- Retained all deliverables on `chore/project-workflow` without commit,
  merge, push or global configuration changes, as requested.
