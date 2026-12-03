"""Phase 9 end-to-end trial: run the `assess-define` agent headless on a client record and summarise what it did.

    .tools/bin/uv run python -m scripts.evidence.ad_trial --client lake-county-fl-ad-trial [--profile-version draft]

The agent runs for real: the plugin's `spec-store` server (role `assess_define`), `epl-read` bound to the client's
environment, and no shell. Its transcript goes under `clients/<client>/out/ad-trial/` (gitignored client data). This
script prints only counts and tool names, never item values.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / "plugin" / "epl-delivery"

PROMPT = """Run Assess & Define for the client in clients/{client}.

The client's profile is not frozen yet: Gate 1 is not approved, so read the profile draft (version "draft") for this
trial and say so in your report. Do not edit the profile.

Draft the configuration spec for two things:
1. The residential walls and fences permit (the fence permit), from the profile's building findings.
2. One other permit type from the profile's in-scope processes, the one the findings describe best: {second}.

For each: map the process, check what the baseline and the bound environment already hold, draft the spec items
(permit type, work class, workflow, fee template and fees, custom fields where the findings give them), record the
fit-gap on each item, open a decision for every value the sources do not give or disagree on, and run the spec
checks. Write the process maps under clients/{client}/out/ad/process-maps/. Report counts from the tools, what is
TBD and what a person must decide or confirm."""

MAPS_PROMPT = """Run the process-mapping step of Assess & Define for the client in clients/{client}.

The client's profile is not frozen yet: Gate 1 is not approved, so read the profile draft (version "draft") for this
trial and say so in your report. Do not edit the profile.

Map exactly these processes, one map file each: {processes}. Use the `process-mapping` skill. The spec already holds
decisions from earlier work: search it first and reuse an open decision instead of opening a second one. Create no
spec item other than a decision. Write each map under clients/{client}/out/ad/process-maps/<process_id>.json. Report
what rests on an inferred or conflicting source, what is TBD and which decisions a person must answer."""


def run(client: str, version: str, second: str, max_turns: int, timeout: int, maps: str | None = None) -> int:
    root = REPO / "clients" / client
    record, out = root / "record", root / "out"
    if not (record / "client.json").exists():
        print(f"no bound record at {record}; run: epl client init {client} --environment <sandbox id>", file=sys.stderr)
        return 2
    trial = out / "ad-trial"
    trial.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "EPL_CLIENT_RECORD": str(record), "EPL_ROLE": "assess_define"}
    tools = ["mcp__plugin_epl-delivery_spec-store", "mcp__plugin_epl-delivery_epl-read", "Skill", "Read", "Glob",
             "Grep", f"Edit(/{out}/ad/process-maps/**)"]  # a path rule must be an Edit rule; it covers the Write tool
    prompt = (MAPS_PROMPT.format(client=client, processes=maps) if maps
              else PROMPT.format(client=client, second=second)).replace('"draft"', f'"{version}"')
    cmd = ["claude", "-p", prompt,
           "--plugin-dir", str(PLUGIN), "--agent", "epl-delivery:assess-define", "--output-format", "stream-json",
           "--verbose", "--allowedTools", *tools, "--max-turns", str(max_turns)]
    proc = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True, text=True, timeout=timeout)
    (trial / "transcript.jsonl").write_text(proc.stdout)
    (trial / "stderr.txt").write_text(proc.stderr)
    return summarise(trial, proc.returncode)


def summarise(trial: Path, returncode: int = 0) -> int:
    events = [json.loads(line) for line in (trial / "transcript.jsonl").read_text().splitlines()
              if line.strip().startswith("{")]
    calls: Counter[str] = Counter()
    errors: Counter[str] = Counter()
    pending: dict[str, str] = {}
    for ev in events:
        message = ev.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for block in content:
            if block.get("type") == "tool_use":
                calls[block["name"]] += 1
                pending[block["id"]] = block["name"]
            elif block.get("type") == "tool_result" and block.get("is_error"):
                errors[pending.get(block.get("tool_use_id"), "?")] += 1
    final = next((e for e in reversed(events) if e.get("type") == "result"), {})
    print(f"exit {returncode}; turns {final.get('num_turns')}; cost ${final.get('total_cost_usd')}")
    print("tool calls:")
    for name, count in sorted(calls.items()):
        print(f"  {name}\t{count}\terrors {errors.get(name, 0)}")
    print(f"transcript: {trial / 'transcript.jsonl'}")
    return 0 if returncode == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--client", required=True)
    parser.add_argument("--profile-version", default="draft")
    parser.add_argument("--second", default="the right-of-way driveway access connection permit")
    parser.add_argument("--maps", help="map only these process ids (comma separated) instead of drafting the spec")
    parser.add_argument("--max-turns", type=int, default=120)
    parser.add_argument("--timeout", type=int, default=3000)
    args = parser.parse_args()
    return run(args.client, args.profile_version, args.second, args.max_turns, args.timeout, args.maps)


if __name__ == "__main__":
    sys.exit(main())
