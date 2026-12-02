"""Parse an environment's `.env` file inside the server process.

Ported from CSProServices `connections/epl_sql.py` (`load_env_file`, see docs/provenance.md). Changed:
an unset `$VAR` reference stays empty instead of falling back to the shell environment, so a stale
shell can never feed a connection setting.
"""

from __future__ import annotations

import re
from pathlib import Path

_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
_ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")


def load_env_file(path: Path) -> dict[str, str]:
    """Parse `export KEY="value"` lines the way the shell would: $VAR and ${VAR} expand inside double
    quotes and bare values, never inside single quotes. References resolve only to earlier lines."""
    values: dict[str, str] = {}
    for line in Path(path).read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _ENV_LINE.match(line)
        if not match:
            continue
        key, raw = match.groups()
        quote = raw[0] if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'" else ""
        if quote:
            raw = raw[1:-1]
        if quote != "'":
            raw = _ENV_REF.sub(lambda ref: values.get(ref.group(1) or ref.group(2), ""), raw)
        values[key] = raw
    return values
