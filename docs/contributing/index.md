# Contribution Guide

### 1. Code Style & Formatting

- Every Python file is formatted by `ruff format`; code under `src/`, `tests/` and `tools/` is
  type-checked by pyright in strict mode.
- uv manages the environment and the tools; see [setup and toolchain](toolchain.md).
- VS Code: extensions, interpreter choice and running scripts; see [VS Code setup](vscode.md).
- Every check runs as a pre-commit hook and again on every pull request; see
  [testing and checks](testing.md) for running them by hand.
- Python 3.13 is the target; see [the Python target](python-version.md).
- Use type hinting

### 2. Naming Conventions

- Use descriptive names, no abbreviations unless absolutely necessary.
- Prefer clarity over brevity.
- Avoid single-letter variables except for trivial loops.

### 3. Docstring
Please read our [docstring documentation](docstring.md)
### 4. Branching & Git Workflow

- Create a feature branch for each task or fix.
- Always pull using rebase to keep history linear.
- PR titles should clearly describe the contribution.
- PRs will be merged into main with squash merge.

### 5. Pull Requests & Reviews

- Every PR must be reviewed by a team member.
- The author merges their own PR after approval.
- The author is responsible for writing the PR summary.
- Delete inactive feature branches.

### 6. Adding an adapter

- One class carrying one port over one library or service; see
  [adding an adapter](adding-an-adapter.md) for where it lives, what it raises, how it is
  tested and how it reaches a run.

### 7. Adding a port method

- One method on a processing port, in both adapters, with its conformance cases; see
  [adding a port method](adding-a-port-method.md) for the row, the annotations, the
  docstring, the adapter obligations per cell and the reviewer's three questions.

---
### Navigation

- [Return to README](../../README.md)
