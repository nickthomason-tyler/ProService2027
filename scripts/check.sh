#!/bin/sh
# Single check command (PLAN.md Phase 1): lint, tests, hygiene scan and plugin validation.
# Uses uv from PATH, or bootstraps it into .tools/ (gitignored) on first run.
set -eu
cd "$(dirname "$0")/.."

if command -v uv >/dev/null 2>&1; then
  UV=uv
else
  if [ ! -x .tools/bin/uv ]; then
    python3 -m venv .tools
    .tools/bin/python -m pip install --quiet --upgrade pip uv
  fi
  UV=.tools/bin/uv
fi

"$UV" sync --quiet
"$UV" run ruff check .
"$UV" run pytest
"$UV" run python -m scripts.hygiene
claude plugin validate plugin/epl-delivery
