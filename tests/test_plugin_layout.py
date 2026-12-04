"""Phase 1: the plugin skeleton loads and every skill follows the skill authoring rules.

The authoring rules come from docs/ARCHITECTURE.md (Skill authoring rules) and apply to every
skill added later, so these tests keep running for the life of the repo.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / "plugin" / "epl-delivery"
NAME_RE = re.compile(r"^[a-z0-9-]{1,64}$")


def _skill_dirs() -> list[Path]:
    return sorted(p.parent for p in (PLUGIN / "skills").glob("*/SKILL.md"))


def _frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    assert match, "SKILL.md must start with YAML frontmatter between --- lines"
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and not line.startswith((" ", "\t")):
            fields[key.strip()] = value.strip()
    return fields, match.group(2)


def test_manifest_names_the_plugin_and_version() -> None:
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["name"] == "epl-delivery"
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])


def test_hooks_file_has_the_wrapper_key() -> None:
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())
    assert isinstance(hooks.get("hooks"), dict)


def test_mcp_file_has_a_server_map() -> None:
    mcp = json.loads((PLUGIN / ".mcp.json").read_text())
    assert isinstance(mcp.get("mcpServers"), dict)


def test_no_claude_md_at_plugin_root() -> None:
    # A CLAUDE.md at the plugin root is not loaded; plugin instructions live in skills.
    assert not (PLUGIN / "CLAUDE.md").exists()


def test_plugin_has_at_least_one_skill() -> None:
    assert _skill_dirs(), "the plugin must ship at least one skill"


@pytest.mark.parametrize("skill_dir", _skill_dirs(), ids=lambda p: p.name)
def test_skill_follows_authoring_rules(skill_dir: Path) -> None:
    fields, body = _frontmatter((skill_dir / "SKILL.md").read_text())
    assert fields.get("name") == skill_dir.name, "frontmatter name must match the folder name"
    assert NAME_RE.fullmatch(fields["name"]), "lowercase letters, numbers and hyphens, at most 64"
    description = fields.get("description", "")
    assert description, "a description is required"
    assert len(description) <= 1024, "description must be at most 1,024 characters"
    assert len(body.splitlines()) < 500, "SKILL.md body must be under 500 lines"


@pytest.mark.parametrize("skill_dir", _skill_dirs(), ids=lambda p: p.name)
def test_skill_references_are_one_level_deep(skill_dir: Path) -> None:
    references = skill_dir / "references"
    if references.exists():
        nested = [p for p in references.rglob("*") if p.is_dir()]
        assert not nested, f"reference files must be one level deep, found {nested}"


def test_every_mcp_server_runs_a_launcher_inside_the_plugin() -> None:
    servers = json.loads((PLUGIN / ".mcp.json").read_text())["mcpServers"]
    assert "spec-store" in servers
    for name, server in servers.items():
        command = server["command"]
        assert command.startswith("${CLAUDE_PLUGIN_ROOT}/"), f"{name} must run a file bundled with the plugin"
        launcher = PLUGIN / command.removeprefix("${CLAUDE_PLUGIN_ROOT}/")
        assert launcher.is_file(), f"{name}: {launcher} is missing"
        assert launcher.stat().st_mode & 0o111, f"{name}: {launcher} is not executable"


SERVER_TOOLS = {
    "spec-store": "epl_delivery.spec.server",
    "intake": "epl_delivery.intake.server",
    "epl-read": "epl_delivery.read.server",
    "legacy-read": "epl_delivery.legacy.server",
    "epl-config": "epl_delivery.config.server",
}


def test_every_mcp_tool_an_agent_lists_is_served() -> None:
    import importlib

    servers = json.loads((PLUGIN / ".mcp.json").read_text())["mcpServers"]
    assert set(servers) == set(SERVER_TOOLS)
    for name, module in SERVER_TOOLS.items():
        assert servers[name]["args"] == ["-m", module], name
    for agent in sorted((PLUGIN / "agents").glob("*.md")):
        fields, _ = _frontmatter(agent.read_text())
        for tool in re.findall(r"mcp__plugin_epl-delivery_([a-z-]+)__(\w+)", fields.get("tools", "")):
            server, tool_name = tool
            assert server in servers, f"{agent.name}: server {server} is not in .mcp.json"
            served = importlib.import_module(SERVER_TOOLS[server]).TOOL_NAMES
            assert tool_name in served, f"{agent.name}: {server} does not serve {tool_name}"
