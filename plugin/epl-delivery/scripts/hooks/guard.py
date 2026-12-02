"""Thin hook script for the epl-delivery guards (R1).

`run-guard.sh` runs it as `python3 -I guard.py <event>`. It puts the plugin's `src` folder on
`sys.path`, imports `epl_delivery.guard.hook` and exits with `main(argv)`. Any exception at import
or run time exits 2, which blocks the call: a guard that cannot run never lets a call through.

Standard library only, Python 3.9: it runs with the system python3, without the project's
virtual environment.
"""

from __future__ import annotations

import os
import sys


def _plugin_root() -> str:
    root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if root:
        return root
    # <root>/scripts/hooks/guard.py: two levels above this script's folder.
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _run() -> int:
    sys.dont_write_bytecode = True  # the installed plugin folder may be read-only
    sys.path.insert(0, os.path.join(_plugin_root(), "src"))
    from epl_delivery.guard import hook

    return hook.main(sys.argv[1:])


if __name__ == "__main__":
    try:
        code = _run()
    except BaseException as exc:  # fail closed: an import or run error blocks the call
        sys.stderr.write(f"[epl-delivery guard] the guard could not run, so the call is blocked: {exc!r}\n")
        code = 2
    sys.exit(code if isinstance(code, int) else 2)
