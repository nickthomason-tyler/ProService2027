"""Read-only SQL lexer for the EPL read path (R1).

Decides whether a piece of T-SQL is a read the `epl-read` server and the hooks accept, and lists the names
it references. Ported from CSProServices `connections/epl_sql.py` (its read-only validation section); R1 adds
the refusal of three- and four-part names and ODBC escapes, the ad hoc single-statement check, `names` and
`quoted_names`.

This is a second layer, not the only one. The environment's SQL user can write (D13), so `epl-read` also runs
every read inside a transaction that is always rolled back: a write that got past this lexer would still leave
the database unchanged.

    check_read_only(sql)   # named library queries: several statements, DECLARE and SET NOCOUNT allowed
    check_ad_hoc(sql)      # the `query` tool: exactly one statement that starts with SELECT or WITH
    names(sql)             # every identifier reference, as a tuple of its dotted parts
    quoted_names(sql)      # the uppercased parts that were bracketed or double-quoted

Standard library only and importable on Python 3.9: the hooks run it with the system `python3`.
"""

from __future__ import annotations

import re
import string
from typing import NamedTuple

__all__ = ["SqlRefused", "check_ad_hoc", "check_read_only", "check_sqlcmd_lines", "names", "quoted_names"]


class SqlRefused(ValueError):
    """The SQL is not a read this path accepts. The message names the offending keyword or name."""


# --- read-only validation (ported) ------------------------------------------

# Defence in depth only: there is no read-only SQL login (D13), so reads also run in a rolled-back transaction.
_FORBIDDEN = (
    "INSERT", "UPDATE", "DELETE", "MERGE", "DROP", "ALTER", "TRUNCATE", "CREATE",
    "EXEC", "EXECUTE", "GRANT", "REVOKE", "DENY", "BACKUP", "RESTORE", "INTO",
    "DBCC", "SHUTDOWN", "KILL", "BULK", "OPENROWSET", "OPENQUERY", "OPENDATASOURCE",
    "RECONFIGURE", "USE", "WAITFOR",
    # transaction control would escape the BEGIN TRAN ... ROLLBACK wrapper
    "COMMIT", "ROLLBACK", "SAVE", "BEGIN",
    # writes / state changes without the classic DML keywords
    "DISABLE", "ENABLE", "WRITETEXT", "UPDATETEXT", "SEND", "RECEIVE", "SETUSER", "REVERT", "SIGNATURE",
)
_FORBIDDEN_RE = re.compile(r"\b(" + "|".join(_FORBIDDEN) + r")\b|\b((?:sp|xp)_\w+)|\b(NEXT\s+VALUE\s+FOR)\b", re.I)
# sqlcmd processes these per line, before SQL parsing, even inside literals. go-sqlcmd's
# colon is optional for RESET/ED/EXIT/QUIT; GO splits batches.
_SQLCMD_LINE_RE = re.compile(r"^\s*(?::|!!|(?:RESET|ED|EXIT|QUIT|GO)\b)", re.I)
_READ_START_RE = re.compile(r"^(SELECT|WITH|DECLARE|SET\s+NOCOUNT\s+(ON|OFF))\b", re.I)


def check_sqlcmd_lines(sql: str) -> None:
    for line in sql.splitlines():
        if _SQLCMD_LINE_RE.match(line):
            raise SqlRefused(f"sqlcmd command / batch lines are not allowed: {line.strip()[:40]!r}")


def _code_only(sql: str) -> str:
    """Replace comments (nested /* */ and --), '...' / "..." literals and [identifiers] with
    spaces, honouring '' "" ]] escapes the way SQL Server does. Unterminated input is refused."""
    out, i, n = [], 0, len(sql)
    while i < n:
        if sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j < 0 else j
            out.append(" ")
        elif sql.startswith("/*", i):
            depth = 0
            while i < n:
                if sql.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif sql.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                    if depth == 0:
                        break
                else:
                    i += 1
            if depth:
                raise SqlRefused("unterminated /* comment")
            out.append(" ")
        elif sql[i] in "'\"[":
            close = "]" if sql[i] == "[" else sql[i]
            i += 1
            while True:
                if i >= n:
                    raise SqlRefused(f"unterminated {close!r} literal/identifier")
                if sql[i] == close:
                    if i + 1 < n and sql[i + 1] == close:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" ")
        else:
            out.append(sql[i])
            i += 1
    return "".join(out)


def check_read_only(sql: str) -> None:
    """Refuse anything that is not a read. Several statements are allowed (named library queries)."""
    check_sqlcmd_lines(sql)
    code = _code_only(sql)
    hit = _FORBIDDEN_RE.search(code)
    if hit:
        raise SqlRefused(f"read-only query contains forbidden keyword {hit.group(0).upper()!r}")
    statements = [s.strip() for s in code.split(";") if s.strip()]
    if not statements:
        raise SqlRefused("query must contain a SELECT")
    for stmt in statements:
        if not _READ_START_RE.match(stmt):
            raise SqlRefused(f"every statement must start with SELECT, WITH or DECLARE: {stmt[:40]!r}")
    if not re.search(r"\b(SELECT|WITH)\b", code, re.I):
        raise SqlRefused("query must contain a SELECT")
    # New in R1.
    tokens = _tokens(sql)
    for tok in tokens:
        if tok.kind == _PUNCT and tok.text in ("{", "}"):
            # An ODBC driver rewrites escapes such as {call proc} before SQL Server sees them.
            raise SqlRefused(f"ODBC escape braces are not allowed: {tok.text!r}")
    for parts in _dotted(tokens):
        if len(parts) > 2:
            raise SqlRefused(f"three- and four-part names are not allowed: {_render(parts)!r}")


# --- ad hoc queries ----------------------------------------------------------

# Reserved words that only ever start a statement, so they cannot appear inside a single SELECT.
_STATEMENT_WORDS = frozenset((
    "DECLARE", "SET", "IF", "WHILE", "PRINT", "RAISERROR", "RETURN", "GOTO", "BREAK", "CONTINUE",
    "CHECKPOINT", "OPEN", "CLOSE", "DEALLOCATE", "READTEXT", "LINENO",
))
_SET_OPERATORS = frozenset(("UNION", "EXCEPT", "INTERSECT"))


def check_ad_hoc(sql: str) -> None:
    """`check_read_only`, plus exactly one statement that starts with SELECT or WITH.

    T-SQL does not need a `;` between statements, so a SELECT at the top level that does not follow
    UNION, EXCEPT, INTERSECT or a WITH clause starts a second statement and is refused too.
    """
    check_read_only(sql)
    statements = [s.strip() for s in _code_only(sql).split(";") if s.strip()]
    if len(statements) != 1:
        raise SqlRefused(f"ad hoc input must be one statement, found {len(statements)}")
    if not re.match(r"(SELECT|WITH)\b", statements[0], re.I):
        raise SqlRefused(f"an ad hoc query must start with SELECT or WITH: {statements[0][:40]!r}")
    # With one statement, every remaining `;` is leading or trailing.
    tokens = [t for t in _tokens(sql) if t != (_PUNCT, ";")]
    for tok in tokens:
        if tok.kind == _WORD and tok.text.upper() in _STATEMENT_WORDS:
            raise SqlRefused(f"an ad hoc query is a single SELECT and cannot use {tok.text.upper()!r}")
    selects_allowed = {0}
    if _is_word(tokens[0], "WITH"):
        main = _after_ctes(tokens)
        if main is None or not _is_word(tokens[main], "SELECT"):
            raise SqlRefused("an ad hoc WITH must define common table expressions (name AS (...)) and then SELECT")
        selects_allowed.add(main)
    depth = 0
    for i, tok in enumerate(tokens):
        if tok == (_PUNCT, "("):
            depth += 1
        elif tok == (_PUNCT, ")"):
            depth -= 1
            if depth < 0:
                raise SqlRefused("unbalanced parentheses")
        elif depth == 0 and _is_word(tok, "SELECT") and i not in selects_allowed and not _after_set_operator(tokens, i):
            raise SqlRefused("ad hoc input must be one statement: a second top-level SELECT starts a new statement")
    if depth:
        raise SqlRefused("unbalanced parentheses")


def _is_word(tok: _Token, keyword: str) -> bool:
    return tok.kind == _WORD and tok.text.upper() == keyword


def _after_set_operator(tokens: list[_Token], i: int) -> bool:
    if i >= 1 and tokens[i - 1].kind == _WORD and tokens[i - 1].text.upper() in _SET_OPERATORS:
        return True
    return i >= 2 and _is_word(tokens[i - 1], "ALL") and _is_word(tokens[i - 2], "UNION")


def _after_parens(tokens: list[_Token], i: int) -> int | None:
    """Index just after the `)` matching the `(` at `i`, or None when it is never closed."""
    depth = 0
    for j in range(i, len(tokens)):
        if tokens[j] == (_PUNCT, "("):
            depth += 1
        elif tokens[j] == (_PUNCT, ")"):
            depth -= 1
            if depth == 0:
                return j + 1
    return None


def _after_ctes(tokens: list[_Token]) -> int | None:
    """For `WITH a [(cols)] AS (...) [, b AS (...)]...`, the index of the token after the last CTE."""
    i, n = 1, len(tokens)
    while True:
        if i >= n or tokens[i].kind not in (_WORD, _DELIMITED):
            return None
        i += 1
        if i < n and tokens[i] == (_PUNCT, "("):
            end = _after_parens(tokens, i)
            if end is None:
                return None
            i = end
        if i >= n or not _is_word(tokens[i], "AS"):
            return None
        i += 1
        if i >= n or tokens[i] != (_PUNCT, "("):
            return None
        end = _after_parens(tokens, i)
        if end is None:
            return None
        i = end
        if i < n and tokens[i] == (_PUNCT, ","):
            i += 1
            continue
        return i if i < n else None


# --- names -------------------------------------------------------------------

def names(sql: str) -> list[tuple[str, ...]]:
    """Every identifier reference outside comments and literals, in order, as a tuple of its dotted parts.

    Brackets and double quotes are removed and their escapes resolved; case is kept; a part left empty
    (`db..t`) is "". Keywords count as names. Variables, numbers and a trailing `*` are not names.
    """
    out = []
    for parts in _dotted(_tokens(sql)):
        kept = ["" if p is None else p.text for p in parts if p is None or p.kind in (_WORD, _DELIMITED)]
        if any(kept):
            out.append(tuple(kept))
    return out


def quoted_names(sql: str) -> set[str]:
    """The uppercased name parts that appeared bracketed or double-quoted (`[ORDER]`, `"ORDER"`).

    A reserved word written bare is a keyword; written delimited it is a name, so callers that skip
    keywords when matching database objects must not skip these.
    """
    return {tok.text.upper() for tok in _tokens(sql) if tok.kind == _DELIMITED and tok.text}


# --- tokenizer ---------------------------------------------------------------

class _Token(NamedTuple):
    kind: str
    text: str  # the identifier with delimiters removed and escapes resolved; otherwise the source text


_WORD = "word"  # bare identifier or keyword, including #temp names
_DELIMITED = "delimited"  # [bracketed] or "double-quoted" identifier
_VARIABLE = "variable"  # @x, @@ROWCOUNT
_NUMBER = "number"
_STRING = "string"  # '...' and N'...'
_DOT = "dot"
_PUNCT = "punct"

_DIGITS = "0123456789"
_NUMBER_RE = re.compile(r"0[xX][0-9A-Fa-f]*|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_PUNCTUATION = frozenset(string.punctuation) - set("'\"[.@#_")
_STAR = (_PUNCT, "*")


def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch in "_@#$"


def _end_of_block_comment(sql: str, i: int) -> int:
    """Index after the nested /* */ comment that starts at `i` (same rules as `_code_only`)."""
    depth, n = 0, len(sql)
    while i < n:
        if sql.startswith("/*", i):
            depth, i = depth + 1, i + 2
        elif sql.startswith("*/", i):
            depth, i = depth - 1, i + 2
            if depth == 0:
                break
        else:
            i += 1
    if depth:
        raise SqlRefused("unterminated /* comment")
    return i


def _end_of_delimited(sql: str, i: int) -> int:
    """Index after the '...', "..." or [...] that starts at `i`, honouring doubled closers."""
    close = "]" if sql[i] == "[" else sql[i]
    j, n = i + 1, len(sql)
    while True:
        if j >= n:
            raise SqlRefused(f"unterminated {close!r} literal/identifier")
        if sql[j] == close:
            if j + 1 < n and sql[j + 1] == close:
                j += 2
                continue
            return j + 1
        j += 1


def _tokens(sql: str) -> list[_Token]:
    """Significant tokens. Comments, whitespace and any character that is not part of T-SQL syntax
    separate tokens but never break a dotted name, so they cannot hide a dot from `_dotted`."""
    out: list[_Token] = []
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j < 0 else j
        elif sql.startswith("/*", i):
            i = _end_of_block_comment(sql, i)
        elif ch == "'":
            j = _end_of_delimited(sql, i)
            out.append(_Token(_STRING, sql[i:j]))
            i = j
        elif ch in "[\"":
            close = "]" if ch == "[" else '"'
            j = _end_of_delimited(sql, i)
            out.append(_Token(_DELIMITED, sql[i + 1:j - 1].replace(close * 2, close)))
            i = j
        elif ch in _DIGITS or (ch == "." and i + 1 < n and sql[i + 1] in _DIGITS):
            m = _NUMBER_RE.match(sql, i)
            out.append(_Token(_NUMBER, m.group(0)))
            i = m.end()
        elif ch == ".":
            out.append(_Token(_DOT, ch))
            i += 1
        elif ch.isalpha() or ch in "_@#":
            j = i + 1
            while j < n and _is_word_char(sql[j]):
                j += 1
            word = sql[i:j]
            if word in ("N", "n") and j < n and sql[j] == "'":  # N'...' is one Unicode literal
                k = _end_of_delimited(sql, j)
                out.append(_Token(_STRING, sql[i:k]))
                i = k
            else:
                out.append(_Token(_VARIABLE if ch == "@" else _WORD, word))
                i = j
        elif ch in _PUNCTUATION:
            out.append(_Token(_PUNCT, ch))
            i += 1
        else:
            i += 1
    return out


def _dotted(tokens: list[_Token]) -> list[list[_Token | None]]:
    """Group tokens into dotted names, each the list of its parts, with None for an empty part (`db..t`).
    A name may start with a dot (`..t`), and a `*` after a dot (`t.*`) ends it."""
    chains: list[list[_Token | None]] = []
    i, n = 0, len(tokens)
    while i < n:
        tok = tokens[i]
        if tok.kind not in (_WORD, _DELIMITED, _VARIABLE, _DOT):
            i += 1
            continue
        parts: list[_Token | None] = []
        if tok.kind == _DOT:
            parts.append(None)
        else:
            parts.append(tok)
            i += 1
        while i < n and tokens[i].kind == _DOT:
            i += 1
            if i < n and (tokens[i].kind in (_WORD, _DELIMITED, _VARIABLE) or tokens[i] == _STAR):
                parts.append(tokens[i])
                i += 1
                if parts[-1] == _STAR:
                    break
            else:
                parts.append(None)
        chains.append(parts)
    return chains


def _render(parts: list[_Token | None]) -> str:
    return ".".join("" if p is None else p.text for p in parts)
