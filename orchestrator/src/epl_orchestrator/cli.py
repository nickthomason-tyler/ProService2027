"""The epl command line, for people.

    epl spec propose  --record DIR --file items.json
    epl spec list     --record DIR [--version V]
    epl spec validate --record DIR [--version V]
    epl spec diff     --record DIR --from V [--to V]
    epl spec confirm  --record DIR --as tyler|client --by NAME (--all | ITEM ...)
    epl spec approve  --record DIR --by NAME

Approving a spec version exists only here, and only in an interactive terminal with a typed
confirmation, so an agent's Bash session cannot approve. --record defaults to EPL_CLIENT_RECORD.
Exit codes: 0 success, 1 findings, 2 refused or bad input.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from epl_delivery.spec.models import SpecValidationError
from epl_delivery.spec.store import FileSpecStore, LifecycleError, Role


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _store(args: argparse.Namespace) -> FileSpecStore:
    return FileSpecStore(Path(args.record), Role.person)


def _version(value: str) -> int | str:
    return "draft" if value == "draft" else int(value)


def _propose(args: argparse.Namespace) -> int:
    items = json.loads(Path(args.file).read_text(encoding="utf-8"))
    store = _store(args)
    for item in items if isinstance(items, list) else [items]:
        store.propose_item(item)
    print(f"proposed {len(items) if isinstance(items, list) else 1} item(s) in the draft")
    return 0


def _list(args: argparse.Namespace) -> int:
    for item in _store(args).list_items(version=_version(args.version)):
        print(f"{item.status.value:10} {item.kind:20} {item.id:40} {item.display_name()}")
    return 0


def _validate(args: argparse.Namespace) -> int:
    findings = _store(args).validate(_version(args.version))
    for f in findings:
        print(f"{f.item_id}  {f.field}  [{f.check}] {f.message}\n    fix: {f.fix}")
    print(f"{len(findings)} finding(s)")
    return 1 if findings else 0


def _diff(args: argparse.Namespace) -> int:
    diff = _store(args).diff(_version(args.from_version), _version(args.to_version))
    print(f"from {diff['from']} to {diff['to']}")
    for item_id in diff["added"]:
        print(f"+ {item_id}")
    for item_id in diff["removed"]:
        print(f"- {item_id}")
    for item_id, rows in diff["changed"].items():
        print(f"~ {item_id}")
        for row in rows:
            print(f"    {row['field']}: {json.dumps(row['from'])} -> {json.dumps(row['to'])}")
    return 0


def _confirm(args: argparse.Namespace) -> int:
    store = _store(args)
    if args.all:
        ids = [i.id for i in store.list_items(status="proposed") if i.owner.value == args.owner]
    else:
        ids = args.items
    if not ids:
        print(f"nothing to confirm for owner {args.owner}")
        return 0
    store.confirm(ids, as_owner=args.owner, by=args.by)
    print(f"confirmed {len(ids)} item(s) as {args.owner}, by {args.by}")
    return 0


def _approve(args: argparse.Namespace) -> int:
    if not _interactive():
        print("epl: spec approval must be run by a person in an interactive terminal", file=sys.stderr)
        return 2
    store = _store(args)
    number = store.draft_version()
    items = store.raw_items("draft")
    findings = store.validate("draft")
    print(f"About to approve spec version {number}: {len(items)} item(s), {len(findings)} finding(s).")
    typed = input(f'Type "approve version {number}" to approve: ').strip()
    if typed != f"approve version {number}":
        print("epl: the phrase did not match; nothing was approved", file=sys.stderr)
        return 2
    manifest = store.approve(by=args.by)
    print(f"approved spec version {manifest.version} ({manifest.item_count} items), sha256 {manifest.content_hash}")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epl", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    top = parser.add_subparsers(dest="area", required=True)
    spec = top.add_parser("spec", help="work with a client's configuration spec")
    cmds = spec.add_subparsers(dest="command", required=True)

    def with_record(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p.add_argument("--record", default=os.environ.get("EPL_CLIENT_RECORD"),
                       help="the client record directory (default: EPL_CLIENT_RECORD)")
        return p

    p = with_record(cmds.add_parser("propose", help="propose items from a JSON file"))
    p.add_argument("--file", required=True)
    p.set_defaults(run=_propose)
    p = with_record(cmds.add_parser("list", help="list items and their status"))
    p.add_argument("--version", default="draft")
    p.set_defaults(run=_list)
    p = with_record(cmds.add_parser("validate", help="run validate_spec"))
    p.add_argument("--version", default="draft")
    p.set_defaults(run=_validate)
    p = with_record(cmds.add_parser("diff", help="compare two versions"))
    p.add_argument("--from", dest="from_version", required=True)
    p.add_argument("--to", dest="to_version", default="draft")
    p.set_defaults(run=_diff)
    p = with_record(cmds.add_parser("confirm", help="confirm proposed items as their owner"))
    p.add_argument("--as", dest="owner", choices=["tyler", "client"], required=True)
    p.add_argument("--by", required=True, help="the name of the person confirming")
    p.add_argument("--all", action="store_true", help="every proposed item this owner owns")
    p.add_argument("items", nargs="*")
    p.set_defaults(run=_confirm)
    p = with_record(cmds.add_parser("approve", help="approve and freeze the draft as the next version"))
    p.add_argument("--by", required=True, help="the name of the person approving")
    p.set_defaults(run=_approve)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.record:
        print("epl: --record is required (or set EPL_CLIENT_RECORD)", file=sys.stderr)
        return 2
    try:
        return args.run(args)
    except (LifecycleError, SpecValidationError) as exc:
        print(f"epl: {exc}", file=sys.stderr)
        return 2
    except KeyError as exc:
        print(f"epl: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
