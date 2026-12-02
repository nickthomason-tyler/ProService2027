"""Repository hygiene scan (PLAN.md Phase 1).

Fails when a file git would commit holds an internal host name, an IPv4 address, a GUID literal
outside test fixtures, a value assigned to a secret-like name, or a name from the local denylist.

    python -m scripts.hygiene          # scan the repo, exit 1 on any finding

Settings: config/hygiene.toml (tracked). Names that must never appear, such as SQL logins and
client names, go in config/hygiene-denylist.local.txt (gitignored), one per line.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

OCTET = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"
IPV4_RE = re.compile(rf"(?<![\w.]){OCTET}\.{OCTET}\.{OCTET}\.{OCTET}(?![\w.])")
GUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
SECRET_RE = re.compile(
    r"(?i)\b[A-Za-z_]*(?:password|passwd|secret|api_?key|token)[A-Za-z_]*\b[\"']?\s*[:=]\s*[\"']?"
    r"(?P<value>[^\s\"'`|,;)]+)"
)
SECRET_PLACEHOLDER_RE = re.compile(r"(?i)^(?:[$<{%]|your|example|changeme|placeholder|x{3,}|\*{3,})")
BACKTICK_SPAN_RE = re.compile(r"`[^`]*`")
MAX_FILE_BYTES = 2_000_000


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str
    excerpt: str

    def render(self) -> str:
        return f"{self.path}:{self.line}: {self.kind}: {self.excerpt}"


@dataclass
class Config:
    internal_domains: list[str] = field(default_factory=list)
    extra_patterns: list[str] = field(default_factory=list)
    denylist: list[str] = field(default_factory=list)
    guid_allowed_under: list[str] = field(default_factory=list)
    denylist_path_exception_files: list[str] = field(default_factory=list)
    ipv4_allowed_in: list[str] = field(default_factory=list)


def load_config(repo: Path) -> Config:
    settings = tomllib.loads((repo / "config" / "hygiene.toml").read_text())
    denylist_file = repo / "config" / "hygiene-denylist.local.txt"
    denylist: list[str] = []
    if denylist_file.exists():
        for raw in denylist_file.read_text().splitlines():
            entry = raw.split("#", 1)[0].strip()
            if entry:
                denylist.append(entry)
    return Config(
        internal_domains=list(settings.get("internal_domains", [])),
        extra_patterns=list(settings.get("extra_patterns", [])),
        denylist=denylist,
        guid_allowed_under=list(settings.get("guid_allowed_under", [])),
        denylist_path_exception_files=list(settings.get("denylist_path_exception_files", [])),
        ipv4_allowed_in=list(settings.get("ipv4_allowed_in", [])),
    )


def _host_patterns(config: Config) -> list[re.Pattern[str]]:
    return [
        re.compile(rf"(?i)\b(?:[a-z0-9-]+\.)+{re.escape(domain)}\b") for domain in config.internal_domains
    ]


def _excerpt(match: re.Match[str]) -> str:
    # Never echo the full secret-like value back; show only where it is.
    text = match.group(0)
    return text if len(text) <= 12 else text[:8] + "..."


def scan_text(path: str, text: str, config: Config) -> list[Finding]:
    findings: list[Finding] = []
    host_patterns = _host_patterns(config)
    extra = [re.compile(p) for p in config.extra_patterns]
    guid_allowed = any(path.startswith(prefix) for prefix in config.guid_allowed_under)
    path_exception = path in config.denylist_path_exception_files
    denylist = [re.compile(rf"(?i)\b{re.escape(name)}") for name in config.denylist]

    for number, line in enumerate(text.splitlines(), start=1):
        for pattern in host_patterns:
            for m in pattern.finditer(line):
                findings.append(Finding(path, number, "hostname", _excerpt(m)))
        for pattern in extra:
            for m in pattern.finditer(line):
                findings.append(Finding(path, number, "pattern", _excerpt(m)))
        for m in ([] if path in config.ipv4_allowed_in else IPV4_RE.finditer(line)):
            if not m.group(0).startswith("127.") and m.group(0) != "0.0.0.0":  # loopback and unspecified
                findings.append(Finding(path, number, "ipv4", _excerpt(m)))
        if not guid_allowed:
            for m in GUID_RE.finditer(line):
                findings.append(Finding(path, number, "guid", _excerpt(m)))
        for m in SECRET_RE.finditer(line):
            value = m.group("value")
            looks_like_code = "(" in value or "[" in value
            if len(value) >= 8 and not looks_like_code and not SECRET_PLACEHOLDER_RE.match(value):
                findings.append(Finding(path, number, "secret", _excerpt(m)))
        if denylist:
            checked = line
            if path_exception:
                # A client name may appear inside a source path written as `code` with a slash.
                checked = BACKTICK_SPAN_RE.sub(lambda s: "" if "/" in s.group(0) else s.group(0), line)
            for pattern in denylist:
                for m in pattern.finditer(checked):
                    findings.append(Finding(path, number, "denylist", m.group(0)))
    return findings


def repo_files(repo: Path) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=repo, check=True, capture_output=True,
    ).stdout.decode()
    return sorted(f for f in out.split("\0") if f)


def scan_repo(repo: Path, config: Config) -> list[Finding]:
    findings: list[Finding] = []
    for rel in repo_files(repo):
        path = repo / rel
        if not path.is_file() or path.stat().st_size > MAX_FILE_BYTES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary files such as screenshots
        findings.extend(scan_text(rel, text, config))
    return findings


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    findings = scan_repo(repo, load_config(repo))
    for finding in findings:
        print(finding.render())
    print(f"hygiene: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
