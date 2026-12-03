"""`epl baseline`: export a clean sandbox's configuration as baseline records, and list them (D33, D34).

The export is read-only: fixed reads through the read-only seam against an environment registered with
`--purpose baseline`. It writes only under the plugin's `data/baseline/<EnerGov build>/`.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from epl_delivery.baseline import export, load
from epl_delivery.db import connection, registry

CONNECT: connection.Connect | None = None  # tests replace it


def _export(args: argparse.Namespace) -> int:
    root = Path(args.out) if args.out else None
    folder, built = export.export(args.environment, root, connect=CONNECT)
    print(f"{args.environment}: wrote {sum(built.counts.values())} baseline items to {folder}")
    for kind, count in sorted(built.counts.items()):
        print(f"  {kind}\t{count}")
    print(f"  skipped\t{len(built.skipped)} (listed in skipped.json with the reason for each)")
    return 0


def _list(args: argparse.Namespace) -> int:
    root = Path(args.out) if args.out else None
    found = load.builds(root)
    if not found:
        print("no baseline records; run: epl baseline export --environment <baseline sandbox id>")
        return 0
    for build in found:
        baseline = load.load(build, root)
        total = sum(baseline.manifest["counts"].values())
        print(f"{build}\t{total} items\t{baseline.manifest['skipped']} skipped\t"
              f"from {baseline.manifest['environment']} on {baseline.manifest['captured']}")
    return 0


def add_parsers(top: argparse._SubParsersAction) -> None:
    group = top.add_parser("baseline", help="baseline records of the clean sandbox").add_subparsers(
        dest="command", required=True)
    p = group.add_parser("export", help="read the baseline sandbox and write baseline records")
    p.add_argument("--environment", required=True, help="a registered baseline sandbox (--purpose baseline)")
    p.add_argument("--out", help="a folder for the records (default: the plugin's data/baseline)")
    p.set_defaults(run=_export, needs_record=False)
    p = group.add_parser("list", help="list exported builds")
    p.add_argument("--out", help="the folder holding the records (default: the plugin's data/baseline)")
    p.set_defaults(run=_list, needs_record=False)


ERRORS = (export.ExportError, load.BaselineMissing, registry.RegistryError, connection.ConnectionRefused)
