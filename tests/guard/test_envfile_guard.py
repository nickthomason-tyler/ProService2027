"""R1: the `.env` deny (`epl_delivery.guard.envfile.check_tool`).

An env file is a path whose basename is `.env`, starts with `.env.` or ends with `.env`. Every env
file in these tests is synthetic and lives in a tmp dir; no real `.env` is read.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from epl_delivery.guard import envfile

ENV_PATHS = [
    "/Users/example/proj/.env",
    "/Users/example/proj/.env.cityview",
    "/Users/example/proj/.env.example",
    "/Users/example/proj/config/prod.env",
    "/Users/example/proj/.ENV",
    ".env",
    "~/.env",
]

NOT_ENV_PATHS = [
    "/Users/example/proj/README.md",
    "/Users/example/proj/.envrc",
    "/Users/example/proj/environment.yaml",
    "/Users/example/proj/config/environments.example.yaml",
    "/Users/example/proj/.env-notes.md",
    "/Users/example/proj/.environment",
    "/Users/example/proj/src/dotenv.py",
]


@pytest.mark.parametrize("path", ENV_PATHS)
@pytest.mark.parametrize("tool", ["Read", "Edit", "Write", "MultiEdit"])
def test_file_tools_deny_env_paths(tool: str, path: str) -> None:
    assert envfile.check_tool(tool, {"file_path": path})


@pytest.mark.parametrize("path", NOT_ENV_PATHS)
@pytest.mark.parametrize("tool", ["Read", "Edit", "Write", "MultiEdit"])
def test_file_tools_allow_other_paths(tool: str, path: str) -> None:
    assert envfile.check_tool(tool, {"file_path": path}) is None


def test_notebook_edit_checks_notebook_path() -> None:
    assert envfile.check_tool("NotebookEdit", {"notebook_path": "/x/.env", "new_source": "x"})
    assert envfile.check_tool("NotebookEdit", {"notebook_path": "/x/analysis.ipynb", "new_source": "x"}) is None


def test_read_through_a_symlink_to_an_env_file_is_denied(tmp_path: Path) -> None:
    target = tmp_path / ".env"
    target.write_text("SYNTHETIC=1\n")
    link = tmp_path / "notes.txt"
    link.symlink_to(target)
    assert envfile.check_tool("Read", {"file_path": str(link)})


@pytest.mark.parametrize("tool", ["Read", "Edit", "Write", "MultiEdit", "NotebookEdit", "Grep"])
@pytest.mark.parametrize("bad", [None, 5, ["/x/.env"], {"p": 1}])
def test_fails_closed_when_a_path_field_is_not_a_string(tool: str, bad: object) -> None:
    field = {"NotebookEdit": "notebook_path", "Grep": "path"}.get(tool, "file_path")
    assert envfile.check_tool(tool, {field: bad, "pattern": "x"})


@pytest.mark.parametrize("path", ENV_PATHS)
def test_grep_denies_an_env_path(path: str) -> None:
    assert envfile.check_tool("Grep", {"pattern": "PASSWORD", "path": path})


@pytest.mark.parametrize(
    "glob",
    [".env*", "*.env", "**/.env", ".env", ".env.local", "*", "**/*", "{.env,*.md}", "*.{env,yaml}", "config/*.env"],
)
def test_grep_denies_a_glob_that_could_match_an_env_file(glob: str) -> None:
    # ripgrep's --glob overrides its ignore rules, so even `*` reaches a gitignored .env.
    assert envfile.check_tool("Grep", {"pattern": "PASSWORD", "path": "/Users/example/proj", "glob": glob})


@pytest.mark.parametrize("glob", ["*.py", "*.md", "**/*.yaml", "src/**/*.ts", "!.env*", "*.{py,md}"])
def test_grep_allows_other_globs(glob: str) -> None:
    assert envfile.check_tool("Grep", {"pattern": "x", "path": "/Users/example/proj", "glob": glob}) is None


def test_grep_allows_a_directory_or_no_path() -> None:
    assert envfile.check_tool("Grep", {"pattern": "x", "path": "/Users/example/proj/docs"}) is None
    assert envfile.check_tool("Grep", {"pattern": "x"}) is None
    assert envfile.check_tool("Grep", {"pattern": "x", "type": "py"}) is None


def test_grep_fails_closed_on_a_glob_that_is_not_a_string() -> None:
    assert envfile.check_tool("Grep", {"pattern": "x", "glob": ["*.py"]})


BASH_DENIED = [
    "cat .env",
    "cat ./.env",
    'cat "$HOME/.env"',
    "cat '/x/y/.env.local'",
    "cat ${HOME}/.env",
    "cat ~/.env",
    "source .env",
    ". ./.env",
    "set -a; source .env.cityview; set +a",
    "python3 x.py --env=/x/.env",
    "wc -l < .env",
    "wc -l <.env",
    "grep -c X .env",
    "cp .env /tmp/x",
    "head prod.env",
    "cat .ENV",
    "cat .env*",
    "cat .e*",
    "cat *.env",
    'cat .e""nv',
    "cat .e\\nv",
    "docker run --env-file .env img",
    "docker run --env-file=.env img",
    "python3 -c \"open('.env').read()\"",
    "EPL_ENV=.env.test ./run.sh",
    "scp jump:.env .",
]

BASH_ALLOWED = [
    "ls -la",
    "git status",
    'node -e "console.log(process.env.HOME)"',
    "docker run --env-file",
    "cat .envrc",
    "cat environment.yaml",
    "cat config/environments.example.yaml",
    "grep -rn dotenv src/",
    "ls *",
    "ls -la *.py",
    "printenv HOME",
    "env | grep PATH",
    "echo $ENV",
    "cat .gitignore",
]


@pytest.mark.parametrize("command", BASH_DENIED)
def test_bash_denies_any_word_naming_an_env_file(command: str) -> None:
    reason = envfile.check_tool("Bash", {"command": command})
    assert reason, f"expected a denial for {command!r}"
    assert "\n" not in reason


@pytest.mark.parametrize("command", BASH_ALLOWED)
def test_bash_allows_commands_without_env_files(command: str) -> None:
    assert envfile.check_tool("Bash", {"command": command}) is None


def test_bash_fails_closed_without_a_command_string() -> None:
    assert envfile.check_tool("Bash", {"command": None})
    assert envfile.check_tool("Bash", {})


@pytest.mark.parametrize("tool", ["Glob", "WebFetch", "mcp__plugin_epl-delivery_spec-store__tyl_epl_profile_item_get"])
def test_other_tools_are_not_checked(tool: str) -> None:
    assert envfile.check_tool(tool, {"pattern": ".env", "url": "https://example.com/.env"}) is None


@pytest.mark.parametrize(
    ("path", "expected"),
    [(".env", True), (".env.x", True), ("a.env", True), (".envrc", False), ("env", False), ("/x/.env/", True)],
)
def test_is_env_path(path: str, expected: bool) -> None:
    assert envfile.is_env_path(path) is expected
