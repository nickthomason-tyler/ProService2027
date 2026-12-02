"""R1: the Bash database-client deny (`epl_delivery.guard.bash.check_command`).

The first two tables port the cases of CSProServices `tests/test_hook_block_raw_sqlcmd.py` (see
docs/provenance.md). One ported allowed case flips: CSProServices allowed its own `epl_sql.py`
wrapper, and here any mention of `epl_sql.py` is denied, because the only read path is `epl-read`.
"""

from __future__ import annotations

import pytest
from epl_delivery.guard import bash, hook

# Ported from CSProServices: every one of these was blocked there and stays blocked here.
PORTED_DENIED = [
    'sqlcmd -S host -Q "UPDATE PMPERMITTYPE SET NAME=1"',
    'set -a; source .env; set +a; sqlcmd -S "$SQLCMD_SERVER" -Q "SELECT 1"',
    "cd /tmp && sqlcmd -i apply.sql",
    "echo x | sqlcmd -S h",
    "/opt/homebrew/bin/sqlcmd -S h -Q 'SELECT 1'",
    "$(which sqlcmd) -S h",
]

# Ported from CSProServices: allowed there and still allowed here.
PORTED_ALLOWED = [
    "grep -rn sqlcmd knowledge/",
    "echo $SQLCMD_SERVER",
    "ls -la",
]

# Ported from CSProServices, where it was allowed. Denied here: epl_sql.py is not a read path.
PORTED_FLIPPED_TO_DENIED = [
    'python3 connections/epl_sql.py query --sql "SELECT 1"',
]

CLIENTS_IN_COMMAND_POSITION = [
    "bcp PMPERMITTYPE out types.dat -S h -c",
    "osql -S h -Q 'SELECT 1'",
    "isql epl-dsn reader",
    "tsql -S h -U reader",
    "mssql-cli -S h -d epl",
    "usql ms://h/epl",
    "sqlpackage /Action:Export /TargetFile:x.bacpac",
    "SQLCMD -S h",
    "./sqlcmd -S h",
    '"/opt/mssql-tools18/bin/sqlcmd" -S h',
    "sqlcmd.exe -S h",
    "\\sqlcmd -S h",
    "s\\qlcmd -S h",
    "sq''lcmd -S h",
    "(sqlcmd -S h)",
    "`sqlcmd -S h -Q 'SELECT 1'`",
    'rows=$(sqlcmd -S h -Q "SELECT 1")',
    "true && sqlcmd -S h",
    "false || bcp x out y",
    "true; sqlcmd -S h",
    "ls\nsqlcmd -S h",
    "{ sqlcmd -S h; }",
    "if true; then sqlcmd -S h; fi",
    "while true; do sqlcmd -S h; done",
    "! sqlcmd -S h",
    "diff <(sqlcmd -S h -Q 'SELECT 1') expected.txt",
]

WRAPPERS_AND_PREFIXES = [
    "env sqlcmd -S h",
    "env -i sqlcmd -S h",
    "/usr/bin/env sqlcmd -S h",
    "exec sqlcmd -S h",
    "time sqlcmd -S h",
    "nohup sqlcmd -S h &",
    "sudo sqlcmd -S h",
    "sudo -u svc sqlcmd -S h",
    "sudo -u svc -E sqlcmd -S h",
    "echo q | xargs sqlcmd -S h",
    "echo q | xargs -n 1 sqlcmd -S h",
    "eval sqlcmd -S h",
    "command sqlcmd -S h",
    "FOO=1 BAR=2 sqlcmd -S h",
    'FOO="a b" sqlcmd -S h',
    "env FOO=1 sqlcmd -S h",
    "timeout 30 sqlcmd -S h",
    "nice -n 5 bcp x out y",
    "watch -n 5 sqlcmd -S h",
    "find . -name '*.sql' -exec sqlcmd -i {} \\;",
    "2>/dev/null sqlcmd -S h",
    "Q=sqlcmd; $Q -S h",
    "alias q='sqlcmd -S h'",
]

LOOKUPS = [
    "command -v sqlcmd",
    "$(command -v sqlcmd) -S h",
    "`which sqlcmd` -S h",
    "which bcp",
    "type -a sqlcmd",
    "whereis osql",
]

SHELL_WRAPPING = [
    "bash -c \"sqlcmd -S h -Q 'SELECT 1'\"",
    "sh -c 'bcp PMPERMITTYPE out x.dat -S h'",
    'zsh -c "sqlcmd"',
    "bash -lc 'sqlcmd -S h'",
    "bash -c sqlcmd",
    'eval "sqlcmd -S h"',
    'ssh jump "sqlcmd -S h"',
    "python3 -c \"import subprocess; subprocess.run(['sqlcmd', '-S', 'h'])\"",
    "python3 -c \"import os; os.system('bcp x out y')\"",
]

DRIVERS = [
    'python3 -c "import pyodbc"',
    "python3 -c 'import pymssql; pymssql.connect()'",
    'python3 -c "from pymssql import _mssql"',
    'python -c "import mssql_python"',
    'python3 -c "import pytds"',
    "python3 -c \"import sqlalchemy; sqlalchemy.create_engine('mssql+pyodbc://h/epl')\"",
    'python3 -c "import sqlalchemy as sa; print(sa.dialects.mssql)"',
    "node -e \"require('mssql')\"",
    "node -e 'const t = require(\"tedious\")'",
    "node --input-type=module -e \"import sql from 'mssql'\"",
    "npm install tedious",
    'python3 -c "import jaydebeapi"',
    "pwsh -c \"Invoke-Sqlcmd -Query 'SELECT 1'\"",
    'pwsh -c "[System.Data.SqlClient.SqlConnection]::new()"',
    'dotnet script -e "new Microsoft.Data.SqlClient.SqlConnection()"',
    "pip install pyodbc",
    "uv add pymssql",
]

CONNECTION_STRINGS = [
    'curl -d "Server=db.example.com;Database=epl" https://example.com/x',
    "echo 'Data Source=db.example.com;Initial Catalog=epl'",
    'echo "Initial Catalog=epl;"',
    'echo "Integrated Security=true;"',
    'echo "Trusted_Connection=yes;"',
    'echo "database=epl;server=db.example.com"',
    "java -jar tool.jar jdbc:sqlserver://db.example.com:1433",
    "java -jar tool.jar JDBC:SQLSERVER://db.example.com",
    'echo "mssql+pymssql://db.example.com/epl"',
    "usql sqlserver://db.example.com/epl",
]

EPL_SQL = [
    "python3 /Users/example/CSProServices/connections/epl_sql.py --env /tmp/x query --file q.sql",
    "python3 connections/epl_sql.py check",
    "python3 -m connections.epl_sql query",
    "cat connections/epl_sql.py",
]

PLUGIN_DB_SERVERS = [
    "plugin/epl-delivery/scripts/run-python.sh -m epl_delivery.read.server",
    ".tools/bin/uv run python -m epl_delivery.read",
    "python3 -m epl_delivery.db.server",
    "python3 -m epl_delivery.legacy.server",
    'python3 -c "from epl_delivery.read import server"',
    'python3 -c "from epl_delivery import read"',
    "python3 plugin/epl-delivery/src/epl_delivery/read/server.py",
]

ALLOWED = [
    "ls -la",
    "git status",
    "git log --oneline -5",
    ".tools/bin/uv run pytest",
    ".tools/bin/uv run pytest tests/guard -q",
    ".tools/bin/uv run python -m scripts.hygiene",
    "claude plugin validate plugin/epl-delivery",
    # Judgment call: sqlcmd inside a quoted string, but not in command position there.
    'echo "use sqlcmd later"',
    'git commit -m "Port the sqlcmd regex"',
    "grep -n Server docs/x.md",
    'grep -n "Data Source" docs/x.md',
    'rg -n "Initial Catalog" docs',
    "cat README.md",
    'python3 -c "import json"',
    "echo bcpx",
    "ls tsql-notes/",
    "npm test",
    'echo "this is tedious"',
    ".tools/bin/uv run python -m epl_delivery.readiness",
    "ls plugin/epl-delivery/src/epl_delivery/",
    "cat plugin/epl-delivery/src/epl_delivery/read/server.py",
    "export SERVER_NAME=x",
    'echo "server: x"',
]


@pytest.mark.parametrize(
    "command",
    PORTED_DENIED
    + PORTED_FLIPPED_TO_DENIED
    + CLIENTS_IN_COMMAND_POSITION
    + WRAPPERS_AND_PREFIXES
    + LOOKUPS
    + SHELL_WRAPPING
    + DRIVERS
    + CONNECTION_STRINGS
    + EPL_SQL
    + PLUGIN_DB_SERVERS,
)
def test_denies_database_access_outside_epl_read(command: str) -> None:
    reason = bash.check_command(command)
    assert reason, f"expected a denial for {command!r}"
    assert "\n" not in reason


@pytest.mark.parametrize("command", PORTED_ALLOWED + ALLOWED)
def test_allows_ordinary_commands(command: str) -> None:
    assert bash.check_command(command) is None


@pytest.mark.parametrize("bad", [None, 123, b"sqlcmd -S h", ["sqlcmd"], {"command": "ls"}])
def test_fails_closed_on_input_that_is_not_a_string(bad: object) -> None:
    assert bash.check_command(bad)  # type: ignore[arg-type]


def test_denial_names_the_epl_read_path() -> None:
    reason = bash.check_command("sqlcmd -S h")
    assert reason and "epl-read" in reason


def test_ignores_non_bash_tools() -> None:
    # Ported: a Write whose content mentions sqlcmd is not a Bash command.
    assert hook.check_pre("Write", {"file_path": "/tmp/notes.md", "content": "sqlcmd -Q 'DROP TABLE x'"}) is None


def test_long_adversarial_input_finishes_quickly() -> None:
    import time

    command = "sudo " + "-a x " * 5000 + "env " * 5000 + "ls"
    started = time.monotonic()
    bash.check_command(command)
    assert time.monotonic() - started < 5
