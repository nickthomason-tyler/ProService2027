"""epl rules list|review: the setup-guide rules and their review status (D18, D34 decision 4).

    epl rules list
    epl rules review --rule ID --by NAME [--draft]      interactive terminal only

A rule is `draft` (its finding is a warning) until a person reviews it (its finding is an error). Reviewing
exists only here, in an interactive terminal with a typed phrase, so an agent's Bash session cannot do it.
"""

from __future__ import annotations

import argparse
import sys

from epl_delivery.spec import setup_rules

ERRORS = (setup_rules.RulesError,)


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _how(rule: setup_rules.Rule) -> str:
    if rule.check:
        return f"check {rule.check}"
    if rule.covered_by:
        return "covered by " + ", ".join(rule.covered_by)
    if rule.enforcement:
        return f"enforced by the {rule.enforcement}"
    return "not implemented"


def _list(args: argparse.Namespace) -> int:
    for rule in setup_rules.load_rules().all:
        who = f" by {rule.reviewed_by} on {rule.reviewed_on}" if rule.status == "reviewed" else ""
        print(f"{rule.id:48} {rule.status}{who}\n    {rule.guide_file}  {rule.group}  {_how(rule)}")
    return 0


def _review(args: argparse.Namespace) -> int:
    if not _interactive():
        print("epl: reviewing a rule must be done by a person in an interactive terminal", file=sys.stderr)
        return 2
    status = "draft" if args.draft else "reviewed"
    rule = setup_rules.check_reviewable(args.rule, args.by)
    print(f"{rule.citation}: {rule.statement}")
    print(f"Its finding will be {'a warning' if status == 'draft' else 'an error'} from now on.")
    phrase = f"return {rule.id} to draft" if status == "draft" else f"review {rule.id}"
    if input(f'Type "{phrase}" to continue: ').strip() != phrase:
        print("epl: the phrase did not match; the rule is unchanged", file=sys.stderr)
        return 2
    done = setup_rules.review(rule.id, by=args.by, status=status)
    by_line = f", by {done.reviewed_by} on {done.reviewed_on}" if status == "reviewed" else ""
    print(f"{done.id} is now {done.status}{by_line}")
    return 0


def add_parsers(top: argparse._SubParsersAction) -> None:
    rules = top.add_parser("rules", help="setup-guide rules and their review status").add_subparsers(
        dest="command", required=True)
    p = rules.add_parser("list", help="list the rules, their status and how each is checked")
    p.set_defaults(run=_list, needs_record=False)
    p = rules.add_parser("review", help="review a rule so its finding becomes an error, as a person")
    p.add_argument("--rule", required=True)
    p.add_argument("--by", required=True, help="the name of the person reviewing")
    p.add_argument("--draft", action="store_true", help="return the rule to draft instead")
    p.set_defaults(run=_review, needs_record=False)
