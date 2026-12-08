# fix-ci.md — Fix a failing GitHub Actions CI

## Goal
Take a repo whose Actions run is red, make it green, and keep it green.

## Steps
1. **Clone** the repo:
   ```bash
   git clone git@github.com:Arindam5294/<repo>.git && cd <repo>
   ```
2. **See what CI runs**:
   ```bash
   ls .github/workflows/
   cat .github/workflows/*.yml
   ```
   Note: the trigger (push / pull_request / schedule / workflow_dispatch), the OS, the
   Python/Node version, and each step.
3. **Reproduce locally in a fresh venv**:
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -e .[dev]    # or the install step from the workflow
   ```
   Run the same commands the workflow runs, in order.
4. **Fix the first real error** — read the traceback, fix the root cause, not the symptom.
   Don't try to fix everything at once.
5. **Run the full quality gate**:
   ```bash
   ruff check .        # lint
   ruff format --check .   # format
   mypy src            # types (if configured)
   pytest -q           # tests
   ```
   Fix until all pass.
6. **Push only when all green**:
   ```bash
   git add -A && git commit -m "ci: fix" && git push
   ```
7. **Confirm the Actions run is green** — open Actions tab, wait for the run tied to your
   commit, confirm status is a green check, not a yellow/red one.

## Gotchas
- **Restart venv** if you see stale packages: `rm -rf .venv && python3 -m venv .venv`.
- CI is often stricter than your machine (different Python version). Match the workflow's
  version.
- A red *previous* run does not mean your push failed — check the run tied to your commit SHA.
- Secrets are not available in local runs; if CI fails only on secrets/network, mock them locally.
- If a lint rule blocks you, fix the code — do not blanket-ignore rules unless the team agreed.
