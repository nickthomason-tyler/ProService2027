"""The epl command line, for people.

    epl spec    propose|list|validate|diff|confirm|approve   the configuration spec
    epl profile propose|list|validate|diff|confirm           the client profile (Phase 8)
    epl gate    status|defer|approve                         gates (Phase 8: Gate 1)
    epl env     register|list|check                          the environment registry (R1)
    epl client  init                                         bind a client record to one environment (R1)
    epl decision list|answer|defer                           A&D decisions, answered by a person (Phase 9)
    epl rules   list|review                                  setup-guide rules; a person reviews one (Phase 9)
    epl ad      generate --record DIR [--out DIR]            write the A&D documents (Phase 9)

    epl spec propose  --record DIR --file items.json
    epl spec validate --record DIR [--version V]
    epl spec diff     --record DIR --from V [--to V]
    epl spec confirm  --record DIR --as tyler|client --by NAME (--all | ITEM ...)
    epl spec approve  --record DIR --by NAME
    epl gate status   --record DIR
    epl gate defer    --record DIR --input ID --owner tyler|client --reason TEXT --by NAME
    epl gate approve  --gate 1 --record DIR --by NAME

Approving a spec version or a gate exists only here, and only in an interactive terminal with a
typed confirmation, so an agent's Bash session cannot approve. --record defaults to
EPL_CLIENT_RECORD. Exit codes: 0 success, 1 findings, 2 refused or bad input.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from epl_delivery import readiness
from epl_delivery.spec.models import SpecValidationError
from epl_delivery.spec.store import FileSpecStore, LifecycleError, Role

from . import ad, baseline, environments, rules


class GateError(Exception):
    pass


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _store(args: argparse.Namespace, collection: str | None = None) -> FileSpecStore:
    return FileSpecStore(Path(args.record), Role.person, collection=collection or args.area)


def _version(value: str) -> int | str:
    return "draft" if value == "draft" else int(value)


# --- spec and profile ------------------------------------------------------------------------


def _propose(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.file).read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else [data]
    store = _store(args)
    for item in items:
        store.propose_item(item)
    print(f"proposed {len(items)} item(s) in the {args.area} draft")
    return 0


def _list(args: argparse.Namespace) -> int:
    for item in _store(args).list_items(version=_version(args.version)):
        print(f"{item.status.value:10} {item.kind:20} {item.id:45} {item.display_name()}")
    return 0


def _validate(args: argparse.Namespace) -> int:
    findings = _store(args).validate(_version(args.version))
    for f in findings:
        cited = f"  rule: {f.rule}" if f.rule else ""
        print(f"{f.item_id}  {f.field}  {f.severity} [{f.check}] {f.message}\n    fix: {f.fix}{cited}")
    errors = sum(f.severity == "error" for f in findings)
    print(f"{len(findings)} finding(s): {errors} error(s), {len(findings) - errors} warning(s)")
    return 1 if errors else 0  # a warning is shown but does not fail the run (D34)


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
        # Decisions are answered or deferred with `epl decision`, never confirmed (D34).
        ids = [i.id for i in store.list_items(status="proposed")
               if i.owner.value == args.owner and i.kind != "decision"]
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


# --- gates -----------------------------------------------------------------------------------


def _gates_path(record: Path) -> Path:
    return Path(record) / "gates.json"


def _load_gates(record: Path) -> dict[str, dict]:
    path = _gates_path(record)
    return json.loads(path.read_text()) if path.exists() else {}


def _checklists(args: argparse.Namespace) -> Path | None:
    return Path(args.checklists) if args.checklists else None


def _gate_status(args: argparse.Namespace) -> int:
    gates = _load_gates(Path(args.record))
    gate = gates.get("1")
    if gate:
        print(
            f"Gate 1: approved by {gate['approved_by']} at {gate['approved_at']}, profile version "
            f"{gate['profile_version']}"
        )
    else:
        print("Gate 1: not approved")
    report = readiness.calculate(Path(args.record), _checklists(args))
    print(
        f"Readiness: {report.provided} of {report.required_total} required inputs provided, "
        f"{len(report.deferred)} deferred, score {report.score}"
    )
    for module, rows in report.modules.items():
        for row in rows:
            if row.status != "provided":
                marker = "required" if row.required else "optional"
                print(f"  {module:24} {row.status:9} {row.owner:7} {marker:9} {row.id}: {row.input}")
    return 0


def _gate_defer(args: argparse.Namespace) -> int:
    deferral = readiness.defer(
        Path(args.record), args.input, owner=args.owner, reason=args.reason, by=args.by, checklist_dir=_checklists(args)
    )
    print(f"deferred {args.input} (owner {deferral.owner}), by {deferral.by}: {deferral.reason}")
    return 0


def _gate_1_conditions(record: Path, checklist_dir: Path | None) -> readiness.Report:
    profile = FileSpecStore(record, Role.observer, collection="profile")
    items = profile.list_items()
    unconfirmed = sorted(
        i.id for i in items if i.kind in ("jurisdiction", "scope_item") and i.status.value != "confirmed"
    )
    if not any(i.kind == "jurisdiction" for i in items):
        raise GateError("Gate 1 needs a jurisdiction item in the client profile")
    if unconfirmed:
        raise GateError(
            "Gate 1 needs the jurisdiction and scope items confirmed; still proposed: " + ", ".join(unconfirmed)
        )
    findings = profile.validate()
    if findings:
        first = findings[0]
        raise GateError(
            f"the client profile has {len(findings)} finding(s); first: {first.item_id} {first.field}: {first.message}"
        )
    report = readiness.calculate(record, checklist_dir)
    if not report.gate1_ready:
        missing = "; ".join(f"{owner}: {', '.join(ids)}" for owner, ids in report.missing_by_owner.items())
        raise GateError(f"Gate 1 needs every required readiness input provided or deferred; missing ({missing})")
    return report


def _gate_approve(args: argparse.Namespace) -> int:
    if args.gate != 1:
        print(f"epl: gate {args.gate} is not available yet; Phase 8 provides Gate 1", file=sys.stderr)
        return 2
    if not _interactive():
        print("epl: gate approval must be run by a person in an interactive terminal", file=sys.stderr)
        return 2
    record = Path(args.record)
    if "1" in _load_gates(record):
        print("epl: [gate] Gate 1 is already approved for this client record", file=sys.stderr)
        return 2
    try:
        report = _gate_1_conditions(record, _checklists(args))
    except GateError as exc:
        print(f"epl: [gate] {exc}", file=sys.stderr)
        return 2
    profile = FileSpecStore(record, Role.person, collection="profile")
    print(
        f"Gate 1: {report.provided} of {report.required_total} required inputs provided, "
        f"{len(report.deferred)} deferred. The profile will be frozen as profile version {profile.draft_version()}."
    )
    typed = input('Type "approve gate 1" to approve: ').strip()
    if typed != "approve gate 1":
        print("epl: the phrase did not match; Gate 1 was not approved", file=sys.stderr)
        return 2
    manifest = profile.approve(by=args.by, require_all_confirmed=False)
    gates = _load_gates(record)
    gates["1"] = {
        "approved_by": args.by,
        "approved_at": datetime.now(UTC).isoformat(),
        "profile_version": manifest.version,
        "content_hash": manifest.content_hash,
        "readiness": {
            "provided": report.provided,
            "required_total": report.required_total,
            "deferred": sorted(report.deferred),
            "score": report.score,
        },
    }
    _gates_path(record).write_text(json.dumps(gates, indent=2, sort_keys=True) + "\n")
    print(f"Gate 1 approved by {args.by}; profile version {manifest.version}, sha256 {manifest.content_hash}")
    return 0


# --- decisions (Phase 9, D34) ------------------------------------------------------------------


def _decision_list(args: argparse.Namespace) -> int:
    store = FileSpecStore(Path(args.record), Role.person)
    decisions = store.list_items(kind="decision")
    if not decisions:
        print("no decisions in the spec draft")
        return 0
    for d in sorted(decisions, key=lambda i: (i.attributes.state != "open", i.attributes.party, i.id)):
        a = d.attributes
        blocks = ", ".join(a.blocks) or "-"
        print(f"{d.id}\t{a.state}\t{a.party}\t{a.decision_kind}\tblocks {blocks}\n    {a.question}")
        if a.proposed:
            print(f"    proposed: {a.proposed}")
        if a.answer or a.defer_reason:
            print(f"    {a.state} by {d.confirmation.by if d.confirmation else '?'}: {a.answer or a.defer_reason}")
    return 0


def _decision_answer(args: argparse.Namespace) -> int:
    FileSpecStore(Path(args.record), Role.person).answer_decision(args.id, answer=args.answer, by=args.by)
    print(f"{args.id} answered by {args.by}; the items it blocked can now be confirmed")
    return 0


def _decision_defer(args: argparse.Namespace) -> int:
    FileSpecStore(Path(args.record), Role.person).defer_decision(args.id, reason=args.reason, by=args.by)
    print(f"{args.id} deferred by {args.by}")
    return 0


# --- parser ----------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epl", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    top = parser.add_subparsers(dest="area", required=True)

    def with_record(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p.add_argument(
            "--record",
            default=os.environ.get("EPL_CLIENT_RECORD"),
            help="the client record directory (default: EPL_CLIENT_RECORD)",
        )
        return p

    for area, help_text in (("spec", "the client's configuration spec"), ("profile", "the client profile")):
        cmds = top.add_parser(area, help=help_text).add_subparsers(dest="command", required=True)
        p = with_record(cmds.add_parser("propose", help="propose items from a JSON file"))
        p.add_argument("--file", required=True)
        p.set_defaults(run=_propose)
        p = with_record(cmds.add_parser("list", help="list items and their status"))
        p.add_argument("--version", default="draft")
        p.set_defaults(run=_list)
        p = with_record(cmds.add_parser("validate", help="run the checks"))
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
        if area == "spec":
            p = with_record(cmds.add_parser("approve", help="approve and freeze the draft as the next version"))
            p.add_argument("--by", required=True, help="the name of the person approving")
            p.set_defaults(run=_approve)

    gate = top.add_parser("gate", help="gates between stages").add_subparsers(dest="command", required=True)

    def with_checklists(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p.add_argument("--checklists", help="readiness checklist folder (default: the plugin's data/readiness)")
        return p

    p = with_checklists(with_record(gate.add_parser("status", help="show gates and readiness")))
    p.set_defaults(run=_gate_status)
    p = with_checklists(with_record(gate.add_parser("defer", help="defer a readiness input, as a person")))
    p.add_argument("--input", required=True)
    p.add_argument("--owner", choices=["tyler", "client"], required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--by", required=True)
    p.set_defaults(run=_gate_defer)
    p = with_checklists(with_record(gate.add_parser("approve", help="approve a gate")))
    p.add_argument("--gate", type=int, required=True)
    p.add_argument("--by", required=True, help="the name of the person approving")
    p.set_defaults(run=_gate_approve)
    decision = top.add_parser("decision", help="A&D decisions in the spec").add_subparsers(
        dest="command", required=True)
    p = with_record(decision.add_parser("list", help="list decisions and what they block"))
    p.set_defaults(run=_decision_list)
    p = with_record(decision.add_parser("answer", help="answer a decision, as a person"))
    p.add_argument("--id", required=True)
    p.add_argument("--answer", required=True)
    p.add_argument("--by", required=True, help="the name of the person answering")
    p.set_defaults(run=_decision_answer)
    p = with_record(decision.add_parser("defer", help="defer a decision, as a person"))
    p.add_argument("--id", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--by", required=True, help="the name of the person deferring")
    p.set_defaults(run=_decision_defer)
    environments.add_parsers(top)
    baseline.add_parsers(top)
    rules.add_parsers(top)
    ad.add_parsers(top)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if getattr(args, "needs_record", True) and not args.record:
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
    except (*environments.ERRORS, *baseline.ERRORS, *rules.ERRORS, *ad.ERRORS) as exc:
        print(f"epl: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
