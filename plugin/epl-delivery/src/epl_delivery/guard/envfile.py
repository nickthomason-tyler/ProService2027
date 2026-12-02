""".env deny (R1, docs/ARCHITECTURE.md "Credentials" and "Hooks").

Secrets live only in `.env` files, and only the server processes read them. `check_tool` returns a
one-line denial reason when a tool call would touch an env file, and None otherwise.

An env file is a path whose basename is `.env`, starts with `.env.` or ends with `.env`
(case-insensitive, because macOS file names are). `.envrc`, `environment.yaml`, `process.env.X`
and a bare `--env-file` flag are not env files.

- Read, Edit, Write, MultiEdit (`file_path`) and NotebookEdit (`notebook_path`): the path, and the
  path a symlink resolves to.
- Grep: `path`, and a `glob` that could match an env file. ripgrep's `--glob` overrides its ignore
  rules, so even `*` would reach a gitignored `.env`.
- Bash: any word naming an env file, quoted or not, with or without a directory, inside
  `--x=...`, `A=...`, `host:...`, a brace list, or a shell glob that could expand to one.

The Bash check is lexical: it also denies commands that only mention an env file name (a grep
pattern, an echo), and it cannot see a name assembled at run time (`f=.e; cat ${f}nv`).

Standard library only, Python 3.9 (the hooks run it with the system python3).
"""

from __future__ import annotations

import fnmatch
import os
import re

REASON = "env files hold credentials that only the plugin's servers may read"

FILE_PATH_FIELDS = {
    "Read": "file_path",
    "Edit": "file_path",
    "Write": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}

# Names a glob is tried against. The dot names follow the shell rule that a leading dot must be
# matched literally; ripgrep globs have no such rule.
_DOT_SAMPLES = (".env", ".env.local", ".env.example", ".env.cityview")
_PLAIN_SAMPLES = ("prod.env", "x.env")
_GLOB_CHARS = re.compile(r"[*?\[]")
_WORD_SPLIT = re.compile(r"[\s;&|()<>`\"']+")
_PART_SPLIT = re.compile(r"[=:,]")
_MAX_EXPANSIONS = 64


def is_env_path(path: str) -> bool:
    """True when the basename of `path` names an env file."""
    name = re.split(r"[/\\]", path.rstrip("/\\"))[-1].lower()
    return name == ".env" or name.startswith(".env.") or name.endswith(".env")


def check_tool(tool_name: str, tool_input: dict) -> str | None:
    """Return why the call is denied, or None when it does not touch an env file."""
    if not isinstance(tool_input, dict):
        return "the tool input is not an object, so it cannot be checked"
    if tool_name in FILE_PATH_FIELDS:
        field = FILE_PATH_FIELDS[tool_name]
        return _check_path(tool_input.get(field), field, required=True)
    if tool_name == "Grep":
        return _check_grep(tool_input)
    if tool_name == "Bash":
        return _check_bash(tool_input.get("command"))
    return None


def _check_path(path: object, field: str, required: bool) -> str | None:
    if path is None and not required:
        return None
    if not isinstance(path, str):
        return f"`{field}` is not a string, so it cannot be checked"
    if is_env_path(path) or _resolves_to_env(path):
        return f"{path!r} is an env file; {REASON}"
    return None


def _resolves_to_env(path: str) -> bool:
    try:
        expanded = os.path.expanduser(path)
        return os.path.lexists(expanded) and is_env_path(os.path.realpath(expanded))
    except (OSError, ValueError):
        return True  # a path that cannot be resolved is treated as an env file (fail closed)


def _check_grep(tool_input: dict) -> str | None:
    # `path` and `glob` are optional, but a key that is present must hold a string (fail closed).
    reason = _check_path(tool_input.get("path"), "path", required="path" in tool_input)
    if reason:
        return reason
    if "glob" not in tool_input:
        return None
    glob = tool_input["glob"]
    if not isinstance(glob, str):
        return "`glob` is not a string, so it cannot be checked"
    for part in _split_globs(glob):
        if _glob_could_match(part, shell=False):
            return f"glob {part!r} could match an env file; {REASON}"
    return None


def _check_bash(command: object) -> str | None:
    if not isinstance(command, str):
        return "the Bash command is not a string, so it cannot be checked"
    # Pass 1 splits on quotes; pass 2 drops quotes and backslashes the way the shell would, so
    # `.e""nv` and `.e\nv` read as `.env`.
    unquoted = command.replace("\\", "").replace('"', "").replace("'", "")
    for text in (command, unquoted):
        for word in _WORD_SPLIT.split(text):
            hit = _word_names_env(word)
            if hit:
                return f"{hit!r} names an env file; {REASON}"
    return None


def _word_names_env(word: str) -> str | None:
    if not word:
        return None
    expansions, complete = _expand_braces(word)
    if not complete and "env" in word.lower():
        return word  # too many alternatives to check one by one (fail closed)
    for expansion in expansions:
        for part in _PART_SPLIT.split(expansion):
            if not part:
                continue
            if _GLOB_CHARS.search(part):
                if _glob_could_match(part, shell=True):
                    return part
            elif is_env_path(part):
                return part
    return None


def _split_globs(glob: str) -> list[str]:
    """Split a Grep glob on whitespace and on commas outside braces, as a list of globs may be."""
    parts: list[str] = []
    for chunk in glob.split():
        depth, start = 0, 0
        for i, ch in enumerate(chunk):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            elif ch == "," and depth == 0:
                parts.append(chunk[start:i])
                start = i + 1
        parts.append(chunk[start:])
    return [p for p in parts if p]


def _glob_could_match(glob: str, shell: bool) -> bool:
    if glob.startswith("!"):
        return False  # an exclusion never selects a file
    expansions, complete = _expand_braces(glob)
    if not complete:
        return True
    for expansion in expansions:
        last = expansion.rstrip("/").rsplit("/", 1)[-1].lower()
        if last == "**":
            last = "*"
        for sample in _DOT_SAMPLES:
            if (not shell or last.startswith(".")) and fnmatch.fnmatchcase(sample, last):
                return True
        for sample in _PLAIN_SAMPLES:
            if (not shell or "env" in last) and fnmatch.fnmatchcase(sample, last):
                return True
    return False


def _expand_braces(text: str) -> tuple[list[str], bool]:
    """Expand `{a,b}` lists the way the shell and ripgrep do. Returns (expansions, complete)."""
    results: list[str] = []
    pending = [text]
    while pending:
        if len(results) + len(pending) > _MAX_EXPANSIONS:
            return results + pending, False
        current = pending.pop()
        group = _first_brace_list(current)
        if group is None:
            results.append(current)
            continue
        start, end, options = group
        pending.extend(current[:start] + option + current[end + 1 :] for option in options)
    return results, True


def _first_brace_list(text: str) -> tuple[int, int, list[str]] | None:
    """Find the first `{...}` holding a top-level comma: (start, end, options), or None."""
    for start, ch in enumerate(text):
        if ch != "{":
            continue
        depth, cuts = 0, [start]
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    if len(cuts) > 1:
                        cuts.append(i)
                        return start, i, [text[a + 1 : b] for a, b in zip(cuts, cuts[1:])]
                    break
            elif text[i] == "," and depth == 1:
                cuts.append(i)
    return None
