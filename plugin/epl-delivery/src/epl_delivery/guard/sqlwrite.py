"""Write-side checker for catalog scripts (Phase 4, docs/design/epl-config.md section 4).

A catalog script is a small language: guards (`IF ... THROW`), `INSERT`, `UPDATE` and `DELETE` on tables its manifest
entry declares, and reads. The `epl-config` server owns everything else: the transaction, DDL, stored procedures and
the cache queue. So this checker refuses a script that carries any of those, and compares every write target and
operation with what the manifest declares:

    check_write_script(sql, declared, parameters) -> WriteAnalysis(writes, variables, statements)

`declared` maps a table name to the operations the entry allows (`insert`, `update`, `delete`). `parameters` are the
names the driver declares (`@Name`). The catalog loader then requires that what the script writes equals what the
entry declares, so a review packet never lists a table the script does not touch.

It works on the lexer's tokens, so a keyword inside a comment, a string literal or a [bracketed name] is never
mistaken for a statement. It is a second layer: the server runs the script in a transaction and compares the row
counts of the declared tables, and the environment's registry decides which database it is.

Standard library only, Python 3.9: the same module is importable by the hooks.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import NamedTuple

from epl_delivery.guard import sqllex
from epl_delivery.guard.sqllex import SqlRefused

__all__ = ["SqlRefused", "WriteAnalysis", "check_write_script"]

# The lexer's tokenizer is shared on purpose: one definition of what is a comment, a literal and a name.
_lex = sqllex._tokens
_dotted = sqllex._dotted
_after_ctes = sqllex._after_ctes
_WORD, _DELIMITED, _VARIABLE, _PUNCT, _DOT = (
    sqllex._WORD, sqllex._DELIMITED, sqllex._VARIABLE, sqllex._PUNCT, sqllex._DOT)
_Lexeme = sqllex._Token

# Words that may not appear anywhere as a bare word. The tool owns transactions, DDL, procedures, variables and
# server-level work; the rest change state without the usual DML words, or hide a write (OUTPUT, MERGE).
_FORBIDDEN = frozenset((
    "BEGIN", "COMMIT", "ROLLBACK", "SAVE", "EXEC", "EXECUTE", "ALTER", "DROP", "TRUNCATE", "CREATE", "MERGE", "USE",
    "GRANT", "REVOKE", "DENY", "BACKUP", "RESTORE", "DBCC", "SHUTDOWN", "KILL", "BULK", "OPENROWSET", "OPENQUERY",
    "OPENDATASOURCE", "RECONFIGURE", "WAITFOR", "WHILE", "GOTO", "DECLARE", "DISABLE", "ENABLE", "SETUSER", "REVERT",
    "PRINT", "RAISERROR", "WRITETEXT", "UPDATETEXT", "SEND", "RECEIVE", "SIGNATURE", "OUTPUT",
))
_SYSTEM_PROC = re.compile(r"^(sp|xp)_", re.I)
_START_WORDS = ("IF", "INSERT", "UPDATE", "DELETE", "SELECT", "THROW", "WITH")
_SCHEMA = "DBO"


class WriteAnalysis(NamedTuple):
    writes: tuple[tuple[str, str], ...]  # sorted, unique (operation, TABLE)
    variables: frozenset[str]  # the @names the script uses, as written, without the @
    statements: int


def check_write_script(sql: str, declared: Mapping[str, Iterable[str]], parameters: Iterable[str]) -> WriteAnalysis:
    """Return what the script writes and which variables it uses, or raise `SqlRefused` naming the problem."""
    allowed = {table.upper(): {op.lower() for op in ops} for table, ops in declared.items()}
    known = {p.lower() for p in parameters}
    sqllex.check_sqlcmd_lines(sql)
    tokens = _lex(sql)
    if not [t for t in tokens if t != (_PUNCT, ";")]:
        raise SqlRefused("the script is empty")
    _forbidden_words(tokens)
    for tok in tokens:
        if tok.kind == _PUNCT and tok.text in ("{", "}"):
            raise SqlRefused(f"ODBC escape braces are not allowed: {tok.text!r}")
    for parts in _dotted(tokens):
        if len(parts) > 2:
            raise SqlRefused(f"three- and four-part names are not allowed: {sqllex._render(parts)!r}")
    count = _statement_shapes(tokens)
    writes = _write_targets(tokens, allowed)
    variables = _variables(tokens, known)
    return WriteAnalysis(tuple(sorted(writes)), frozenset(variables), count)


def _is(tok: _Lexeme | None, word: str) -> bool:
    return tok is not None and tok.kind == _WORD and tok.text.upper() == word


def _forbidden_words(tokens: list[_Lexeme]) -> None:
    for i, tok in enumerate(tokens):
        if tok.kind != _WORD:
            continue
        upper = tok.text.upper()
        if upper in _FORBIDDEN:
            raise SqlRefused(f"a catalog script may not use {upper}: the tool owns transactions, DDL, procedures "
                             "and variables")
        if _SYSTEM_PROC.match(tok.text):
            raise SqlRefused(f"system procedures are not allowed: {tok.text!r}")
        if upper == "NEXT" and _is(tokens[i + 1] if i + 1 < len(tokens) else None, "VALUE") \
                and _is(tokens[i + 2] if i + 2 < len(tokens) else None, "FOR"):
            raise SqlRefused("NEXT VALUE FOR changes a sequence and is not allowed")


def _table_name(tokens: list[_Lexeme], j: int) -> tuple[str, int]:
    """The table named at `j` and the index after it. A schema other than dbo, a variable or a #temp name keeps
    its own spelling, so it is never mistaken for a declared table."""
    if j >= len(tokens) or tokens[j].kind not in (_WORD, _DELIMITED, _VARIABLE):
        raise SqlRefused("a write must name its table directly, not a subquery or an alias")
    parts = [tokens[j].text]
    j += 1
    if j + 1 < len(tokens) and tokens[j].kind == _DOT and tokens[j + 1].kind in (_WORD, _DELIMITED):
        parts.append(tokens[j + 1].text)
        j += 2
    if len(parts) == 2 and parts[0].upper() == _SCHEMA:
        return parts[1].upper(), j
    return ".".join(parts).upper(), j


def _write_targets(tokens: list[_Lexeme], allowed: dict[str, set[str]]) -> set[tuple[str, str]]:
    writes: set[tuple[str, str]] = set()
    set_ok: set[int] = set()
    n = len(tokens)
    for i, tok in enumerate(tokens):
        if tok.kind != _WORD:
            continue
        upper = tok.text.upper()
        if upper == "INSERT":
            j = i + 1
            if j < n and _is(tokens[j], "INTO"):
                j += 1
            table, _ = _table_name(tokens, j)
            _require(allowed, "insert", table)
            writes.add(("insert", table))
        elif upper == "UPDATE":
            table, j = _table_name(tokens, i + 1)
            _require(allowed, "update", table)
            if not (j < n and _is(tokens[j], "SET")):
                raise SqlRefused("UPDATE must be written UPDATE <table> SET ...")
            set_ok.add(j)
            writes.add(("update", table))
        elif upper == "DELETE":
            if not (i + 1 < n and _is(tokens[i + 1], "FROM")):
                raise SqlRefused("DELETE must be written DELETE FROM <table>, with no alias, TOP or join form")
            table, _ = _table_name(tokens, i + 2)
            _require(allowed, "delete", table)
            writes.add(("delete", table))
        elif upper == "INTO" and not (i > 0 and _is(tokens[i - 1], "INSERT")):
            raise SqlRefused("INTO is allowed only after INSERT; SELECT ... INTO creates a table")
        elif upper == "SET" and i not in set_ok:
            raise SqlRefused("SET is allowed only inside UPDATE; the tool sets session options itself")
    return writes


def _require(allowed: dict[str, set[str]], operation: str, table: str) -> None:
    if table not in allowed:
        raise SqlRefused(f"{operation.upper()} on {table} is not declared in the catalog entry")
    if operation not in allowed[table]:
        raise SqlRefused(f"{operation.upper()} on {table} is not declared in the catalog entry "
                         f"(it declares {', '.join(sorted(allowed[table]))})")


def _variables(tokens: list[_Lexeme], known: set[str]) -> set[str]:
    used: set[str] = set()
    for tok in tokens:
        if tok.kind != _VARIABLE or tok.text.startswith("@@"):
            continue
        name = tok.text[1:]
        if name.lower() not in known:
            raise SqlRefused(f"the script uses @{name}, which the catalog entry does not declare as a parameter")
        used.add(name)
    return used


def _statement_shapes(tokens: list[_Lexeme]) -> int:
    statements: list[list[_Lexeme]] = [[]]
    for tok in tokens:
        if tok == (_PUNCT, ";"):
            statements.append([])
        else:
            statements[-1].append(tok)
    count = 0
    for stmt in statements:
        if not stmt:
            continue
        count += 1
        first = stmt[0]
        if first.kind != _WORD or first.text.upper() not in _START_WORDS:
            shown = first.text[:20]
            raise SqlRefused(f"a statement must start with {', '.join(_START_WORDS)}, not {shown!r}")
        if first.text.upper() == "WITH":
            main = _after_ctes(stmt)
            if main is None or not _is(stmt[main], "SELECT"):
                raise SqlRefused("a statement that starts with WITH may only lead a SELECT: "
                                 "a common table expression can write to its base table")
    return count
