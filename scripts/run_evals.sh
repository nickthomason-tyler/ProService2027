#!/bin/sh
# Run the plugin's eval suite on a freshly built throwaway client record (PLAN.md Phase 5).
#
#   scripts/run_evals.sh [claude plugin eval options]      e.g. --case 'config-fees-*' --runs 3
#
# The config evals set EVAL_EPL_CLIENT_RECORD to /tmp/epl-eval-record in their front matter, and the hooks append to
# that record's audit log, so every run starts from a new one. A run never publishes (D26) and runs one agent at a
# time, because the cases share the record. EPL_EVAL_RECORD changes the path for the wrapper's own tests only: the
# cases name the default.
set -eu
cd "$(dirname "$0")/.."

if command -v uv >/dev/null 2>&1; then
  UV=uv
elif [ -x .tools/bin/uv ]; then
  UV=.tools/bin/uv
else
  echo "uv is not installed; run scripts/check.sh once to bootstrap it" >&2
  exit 1
fi

RECORD=${EPL_EVAL_RECORD:-/tmp/epl-eval-record}
"$UV" run python -m scripts.eval_record "$RECORD"
exec claude plugin eval plugin/epl-delivery --no-publish --concurrency 1 "$@"
