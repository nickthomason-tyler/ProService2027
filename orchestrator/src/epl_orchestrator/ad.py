"""`epl ad generate`: write the Assess & Define documents for a client record (Phase 9, D34 section 8).

The documents are generated from the frozen profile, the draft spec, the decisions and the process maps. Nothing in
the record changes. The command prints the counts of plain, Verify, TBD and Conflict statements and the
consultant's worklist, so the person who runs it sees what needs work before the client does.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from epl_delivery.ad import documents
from epl_delivery.documents.word import DEFAULT_AUTHOR

WORKLIST_SHOWN = 25


class AdError(Exception):
    pass


def _generate(args: argparse.Namespace) -> int:
    record = Path(args.record)
    if not (record / "profile").exists() and not (record / "spec").exists():
        raise AdError(f"no client record at {record}; create one with `epl client init`")
    out_root = record.parent / "out"
    target = Path(args.out) if args.out else out_root / "ad" / "documents"
    inputs = documents.load_inputs(record, out_root)
    report = documents.generate_all(inputs, target, author=args.author or DEFAULT_AUTHOR)
    totals = report["totals"]
    print(f"wrote {len(report['documents'])} documents to {target}")
    for doc in report["documents"]:
        print(f"  {doc['file']}")
    print(f"{totals['total']} statements: {totals['plain']} plain, {totals['verify']} verify, "
          f"{totals['tbd']} TBD, {totals['conflict']} conflict")
    work = report["worklist"]
    print(f"worklist ({len(work)}): what a person must settle before the client sees these")
    for w in work[:WORKLIST_SHOWN]:
        print(f"  [{w['flag']}] {w['item_id']}\t{w['document']}, {w['section']}\t{w['text']}")
    if len(work) > WORKLIST_SHOWN:
        print(f"  ... and {len(work) - WORKLIST_SHOWN} more, all listed in {target / 'report.json'}")
    return 0


def add_parsers(top: argparse._SubParsersAction) -> None:
    group = top.add_parser("ad", help="Assess & Define documents").add_subparsers(dest="command", required=True)
    p = group.add_parser("generate", help="write the A&D documents for a client record")
    p.add_argument("--record", default=os.environ.get("EPL_CLIENT_RECORD"),
                   help="the client record directory (default: EPL_CLIENT_RECORD)")
    p.add_argument("--out", help="a folder for the documents (default: <client>/out/ad/documents)")
    p.add_argument("--author", help="the author named on each document (default: the Tyler template author)")
    p.set_defaults(run=_generate, needs_record=True)


ERRORS = (AdError,)
