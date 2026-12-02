"""Bash database-client deny (R1, docs/ARCHITECTURE.md "Hooks").

`check_command` returns a one-line denial reason when a Bash command could reach a database some
other way than the plugin's `epl-read` tools, and None otherwise. It denies:

- a database client (`sqlcmd`, `bcp`, `osql`, `isql`, `tsql`, `mssql-cli`, `usql`, `sqlpackage`) in
  command position, including behind a path, `VAR=value` prefixes, wrappers such as `env`, `sudo`,
  `xargs`, `timeout` or `bash -c`, inside `$(...)`, backticks or a quoted command string, and a
  lookup of one (`which sqlcmd`, `command -v sqlcmd`);
- a database driver (`pyodbc`, `pymssql`, `pytds`, `tedious`, `Invoke-Sqlcmd` and so on);
- a connection string (`Server=...;`, `jdbc:sqlserver:`, `mssql+...://`, `sqlserver://`);
- any mention of `epl_sql` (the CSProServices wrapper, which reads a `.env` and can write);
- starting the plugin's database servers (`epl_delivery.read`, `.db`, `.legacy`), whose processes
  read credentials.

The command-position check ports the regex of CSProServices `.claude/hooks/block_raw_sqlcmd.py`
(see docs/provenance.md) as a linear segment and token scan. Unlike the source, it fails closed:
input that is not a string is denied.

The check is lexical. It cannot see a script file that imports a driver, a client name assembled
from variables at run time, or a client renamed on disk. `epl-read` enforcing its own rules (D20)
and the SQL user's database scope are the controls that do not depend on it.

Standard library only, Python 3.9 (the hooks run it with the system python3).
"""

from __future__ import annotations

import re

READ_PATH = "use the epl-delivery epl-read tools for database reads"

CLIENTS = frozenset({"sqlcmd", "bcp", "osql", "isql", "tsql", "mssql-cli", "usql", "sqlpackage"})

# Words after which the next word is still in command position. Flags after them are skipped, and
# any flag may take one value (`sudo -u svc sqlcmd`, `nice -n 5 bcp`, `bash -c sqlcmd`).
_PREFIX_WORDS = frozenset(
    {
        "!", "then", "do", "else", "elif", "if", "while", "until", "time", "coproc",
        "env", "exec", "eval", "command", "builtin", "nohup", "sudo", "doas", "xargs", "nice",
        "ionice", "stdbuf", "caffeinate", "unbuffer", "nocorrect", "noglob", "script",
        "which", "whereis", "type", "hash",
        "bash", "sh", "zsh", "dash", "ksh", "fish", "csh", "tcsh",
    }
)  # fmt: skip

# Wrappers that take positional arguments before the command they run (`timeout 30 sqlcmd`,
# `ssh jump sqlcmd`). Any later word in the same segment that names a client is denied.
_POSITIONAL_WRAPPERS = frozenset(
    {"timeout", "gtimeout", "watch", "ssh", "su", "runuser", "flock", "parallel", "chroot"}
)

# Where a new command can start: shell separators and grouping, command and process substitution,
# `find -exec`, and quotes (a quoted string may be a command string, as in `bash -c "sqlcmd ..."`).
_SEGMENT_SPLIT = re.compile(r"\$\(|[<>]\(|\s-(?:exec|execdir|ok|okdir)\s|[;&|(){}`\n\r\"']")
_SEGMENT_SPLIT_UNQUOTED = re.compile(r"\$\(|[<>]\(|\s-(?:exec|execdir|ok|okdir)\s|[;&|(){}`\n\r]")
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=(.*)$", re.S)
_REDIRECT = re.compile(r"^\d*(?:>>|>&|&>|>|<)(.*)$", re.S)
_CLIENT_VALUE = re.compile(r"(?i)(?:^|[\s;&|(=])[A-Za-z_][A-Za-z0-9_]*=[\"']*(?:[^\s;&|()\"']*/)?([A-Za-z0-9_.-]+)")

_DRIVERS = re.compile(
    r"(?i)(?<![\w.-])(?:pyodbc|pymssql|_mssql|mssql_python|pytds|python-tds|jaydebeapi|go-mssqldb|mssql-jdbc)(?![\w-])"
    r"|System\.Data\.SqlClient|Microsoft\.Data\.SqlClient|Invoke-Sqlcmd"
    r"|(?:require\s*\(\s*|from\s+|import\s+)[\"'](?:mssql|tedious)(?:/[^\"']*)?[\"']"
    r"|\b(?:npm|npx|pnpm|yarn|bun)\b[^\n;&|]*?(?<![\w.-])(?:mssql|tedious)(?![\w-])"
)
_SQLALCHEMY = re.compile(r"(?i)sqlalchemy")
_MSSQL = re.compile(r"(?i)mssql")

_CONN_KEYS = r"(?:server|data\s+source|initial\s+catalog|integrated\s+security|trusted_connection)"
_CONNECTION_STRING = re.compile(
    r"(?i)(?:^|[\s;\"'(])" + _CONN_KEYS + r"\s*=[^;\n]*;"
    r"|;\s*" + _CONN_KEYS + r"\s*="
    r"|jdbc:sqlserver:|mssql\+|sqlserver://|mssql://"
)
_EPL_SQL = re.compile(r"(?i)\bepl_sql\b")
_PLUGIN_DB_MODULE = re.compile(
    r"epl_delivery\.(?:read|db|legacy)\b|\bfrom\s+epl_delivery\s+import\s+[^\n;]*\b(?:read|db|legacy)\b"
)
_PLUGIN_DB_PATH = re.compile(
    r"(?i)(?:\bpython[0-9.]*|\buv\s+run|run-python\.sh)\b[^\n;&|]*epl_delivery/(?:read|db|legacy)/"
)


def check_command(command: str) -> str | None:
    """Return why `command` is denied, or None when it may run."""
    if not isinstance(command, str):
        return "the Bash command is not a string, so it cannot be checked"
    for check in (_check_epl_sql, _check_plugin_servers, _check_drivers, _check_connection_string, _check_clients):
        reason = check(command)
        if reason:
            return reason
    return None


def _check_epl_sql(command: str) -> str | None:
    if _EPL_SQL.search(command):
        return f"epl_sql.py is not a read path here; {READ_PATH}"
    return None


def _check_plugin_servers(command: str) -> str | None:
    if _PLUGIN_DB_MODULE.search(command) or _PLUGIN_DB_PATH.search(command):
        return "the plugin's database servers read credentials and start only from Claude Code, not from Bash"
    return None


def _check_drivers(command: str) -> str | None:
    match = _DRIVERS.search(command)
    if match:
        return f"database driver {match.group(0).strip()!r} in a Bash command; {READ_PATH}"
    if _SQLALCHEMY.search(command) and _MSSQL.search(command):
        return f"SQLAlchemy with an MSSQL dialect in a Bash command; {READ_PATH}"
    return None


def _check_connection_string(command: str) -> str | None:
    if _CONNECTION_STRING.search(command):
        return f"a database connection string in a Bash command; {READ_PATH}"
    return None


def _check_clients(command: str) -> str | None:
    # Pass 1 keeps the text as written; quotes start new segments, so a quoted command string is
    # scanned as a command. Pass 2 removes quotes and backslashes the way the shell would, so
    # `s\qlcmd` and `sq''lcmd` read as `sqlcmd`.
    unquoted = command.replace("\\", "").replace('"', "").replace("'", "")
    for text, splitter in ((command, _SEGMENT_SPLIT), (unquoted, _SEGMENT_SPLIT_UNQUOTED)):
        for match in _CLIENT_VALUE.finditer(text):
            if _client_name(match.group(1)):
                return f"{match.group(1)!r} is a database client; {READ_PATH}"
        for segment in splitter.split(text):
            name = _scan_segment(segment.split())
            if name:
                return f"{name!r} is a database client; {READ_PATH}"
    return None


def _client_name(word: str) -> str | None:
    name = word.strip("\"'\\").rsplit("/", 1)[-1].lower()
    if name.endswith(".exe"):
        name = name[:-4]
    return name if name in CLIENTS else None


def _base(word: str) -> str:
    return word.strip("\"'\\").rsplit("/", 1)[-1].lower()


def _scan_segment(tokens: list[str]) -> str | None:
    """Return a client name found in command position in one segment, or None.

    A worklist over (state, index) pairs, each visited once, keeps this linear in the number of
    tokens: "cmd" means tokens[index] is in command position, "flags" means tokens[index] follows a
    prefix word and may be one of its flags. Both readings of a flag (with and without a value) are
    followed, so the scan over-approximates rather than guesses.
    """
    count = len(tokens)
    if not count:
        return None
    # first_client_from[i]: the first client named at or after token i, for positional wrappers.
    first_client_from: list[str | None] = [None] * (count + 1)
    for i in range(count - 1, -1, -1):
        first_client_from[i] = _client_name(tokens[i]) or first_client_from[i + 1]
    todo = [("cmd", 0)]
    seen = set()
    while todo:
        state, i = todo.pop()
        if i >= count or (state, i) in seen:
            continue
        seen.add((state, i))
        token = tokens[i]
        if state == "flags":
            if token.startswith("-"):
                todo.append(("flags", i + 1))  # a flag with no value
                todo.append(("flags", i + 2))  # a flag whose value is tokens[i + 1]
            else:
                todo.append(("cmd", i))
            continue
        if _ASSIGNMENT.match(token):
            todo.append(("cmd", i + 1))
            continue
        redirect = _REDIRECT.match(token)
        if redirect:
            todo.append(("cmd", i + (1 if redirect.group(1) else 2)))
            continue
        name = _client_name(token)
        if name:
            return name
        base = _base(token)
        if base in _PREFIX_WORDS:
            todo.append(("flags", i + 1))
        elif base in _POSITIONAL_WRAPPERS and first_client_from[i + 1]:
            return first_client_from[i + 1]
    return None
