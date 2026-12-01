#!/bin/sh
# Runs the plugin's Python code (decision D3) in an environment that uv manages.
# Installed plugins keep the environment in ${CLAUDE_PLUGIN_DATA}; a development checkout keeps it
# in plugin/epl-delivery/.data (gitignored). Nothing is written to stdout before Python starts,
# because stdout carries the MCP protocol.
set -eu
ROOT="${CLAUDE_PLUGIN_ROOT:-$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)}"
DATA="${CLAUDE_PLUGIN_DATA:-$ROOT/.data}"

if command -v uv >/dev/null 2>&1; then
  UV=uv
elif [ -x "$ROOT/../../.tools/bin/uv" ]; then
  UV="$ROOT/../../.tools/bin/uv"   # development checkout of the ProServices2027 repo
else
  echo "epl-delivery: uv is required to run the plugin's servers (https://docs.astral.sh/uv/)" >&2
  exit 127
fi

mkdir -p "$DATA"
export UV_PROJECT_ENVIRONMENT="$DATA/venv"
exec "$UV" run --quiet --no-dev --project "$ROOT" python "$@"
