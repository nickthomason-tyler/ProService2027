#!/bin/sh
# Hook wrapper for the epl-delivery guards (R1). hooks/hooks.json runs it in exec form with one
# event argument: pre, post or post_failure. It fails closed: when it cannot start the guard it
# exits 2, which blocks the call the same way a denial does (and onFailure "block" covers a
# wrapper that cannot start at all). Only shell builtins run before python3, so a bare PATH works.
# Nothing is written to stdout.
set -u

if [ -n "${CLAUDE_PLUGIN_ROOT:-}" ]; then
  ROOT=$CLAUDE_PLUGIN_ROOT
else
  case $0 in
    */*) HOOKS_DIR=${0%/*} ;;
    *) HOOKS_DIR=. ;;
  esac
  if ! ROOT=$(CDPATH= cd -- "$HOOKS_DIR/../.." 2>/dev/null && pwd); then
    echo "[epl-delivery guard] cannot resolve the plugin root, so the call is blocked" >&2
    exit 2
  fi
fi

if ! PYTHON=$(command -v python3 2>/dev/null) || [ -z "$PYTHON" ]; then
  echo "[epl-delivery guard] python3 is not on PATH, so the call is blocked" >&2
  exit 2
fi

GUARD=$ROOT/scripts/hooks/guard.py
if [ ! -f "$GUARD" ]; then
  echo "[epl-delivery guard] $GUARD is missing, so the call is blocked" >&2
  exit 2
fi

exec "$PYTHON" -I "$GUARD" "$@"
