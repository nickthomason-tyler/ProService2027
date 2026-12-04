"""`epl env` and `epl client init`, for people (R1).

    epl env register --id ID --kind sandbox|test|implementation --env-file PATH --by NAME
                     [--system epl|legacy_cityview] [--server HOST,PORT] [--database DB]
                     [--marker TABLE] [--purpose build|baseline] [--changed-by-login LOGIN]
                                                                              interactive terminal only
    epl env list                                                              ids, kinds and databases
    epl env check ID                                                          does the fingerprint match?
    epl client init CLIENT_ID --environment ENV_ID [--legacy ENV_ID ...] [--root DIR]
                                                                              bind a client record

Registering an environment needs a human every time (docs/DECISIONS.md): the person sees the fingerprint
the connection observes, confirms that the SQL user is scoped to this one database with no grants on any
production database, and types the phrase. Production is never registered (O13). The registry path is
`EPL_REGISTRY`, or `~/.config/epl-delivery/environments.yaml` (D28).
"""

from __future__ import annotations

import argparse
import getpass
import importlib.metadata
import json
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from epl_delivery.db import connection, dotenv, library, registry

CONNECT: connection.Connect | None = None  # tests replace this; None means the mssql-python driver
CLIENT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
MARKERS = {"legacy_cityview": "LookupPRTypePermit"}  # a table every CityView database has (Phase 8b, D29)


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _err(message: str) -> int:
    print(f"epl: {message}", file=sys.stderr)
    return 2


def _register(args: argparse.Namespace) -> int:
    if not _interactive():
        return _err("registering an environment must be done by a person in an interactive terminal")
    path = registry.default_path()
    env_file = Path(args.env_file).expanduser().resolve()
    if not env_file.is_file():
        return _err(f"no .env at {env_file}")
    if path.is_file() and args.id in registry.load(path).environments:
        return _err(f"environment {args.id!r} is already registered in {path}")
    values = dotenv.load_env_file(env_file)
    server = args.server or values.get("SQLCMD_SERVER")
    if server and "," not in server and values.get("SQLCMD_PORT"):
        server = f"{server},{values['SQLCMD_PORT']}"
    database = args.database or values.get("SQLCMD_DATABASE")
    if not server or not database:
        return _err("give --server and --database, or set SQLCMD_SERVER and SQLCMD_DATABASE in the .env")
    placeholder = {f: "?" for f in registry.FINGERPRINT_FIELDS[registry.System(args.system)]}
    marker = args.marker or MARKERS.get(args.system)
    if marker:
        placeholder["marker"] = marker
    draft = registry.Environment(
        id=args.id, system=args.system, kind=args.kind, server=server, database=database, env_file=str(env_file),
        fingerprint=placeholder, scope_confirmed=True, registered_by=args.by, registered_on=date.today().isoformat(),
        allow_draft_scripts=args.kind == "sandbox" and args.purpose != "baseline", purpose=args.purpose,
        changed_by_login=args.changed_by_login,
    )
    creds = connection.credentials(draft, env_file)
    conn = connection.open_connection(draft, creds, CONNECT)
    try:
        cursor = conn.cursor()
        observed, login = connection.read_fingerprint(cursor, args.system, marker)
        cursor.close()
    finally:
        conn.close()
    if marker and observed.get("marker") != marker:
        return _err(f"the database has no {marker} table, so it is not a {args.system} database; nothing was "
                    "registered")
    print(f"Environment {args.id}: {args.system}, kind {args.kind}"
          + (", the reference baseline (never takes draft scripts or catalog writes)" if args.purpose == "baseline"
             else ""))
    print(f"  server {draft.host},{draft.port}, database {database}, SQL login {login}")
    print("  The connection observed this fingerprint, which every later connection must match:")
    for key, value in observed.items():
        print(f"    {key}: {value}")
    scoped = input(
        f"Is this a {args.kind} environment, not Production, and is its SQL user scoped to this one database with "
        "no grants on any production database on the same instance? [yes/no] "
    ).strip().lower()
    if scoped != "yes":
        return _err("not confirmed; nothing was registered")
    phrase = f"register {args.id}"
    if input(f'Type "{phrase}" to register it: ').strip() != phrase:
        return _err("the phrase did not match; nothing was registered")
    env = draft.model_copy(update={"fingerprint": {k: str(v or "") for k, v in observed.items()}})
    registry.add(path, registry.Environment(**env.model_dump()))
    print(f"Registered {args.id} in {path}")
    return 0


def _list(args: argparse.Namespace) -> int:
    reg = registry.load(registry.default_path())
    for env in reg.environments.values():
        purpose = "\tbaseline" if env.purpose == "baseline" else ""
        print(f"{env.id}\t{env.system}\t{env.kind}{purpose}\t{env.database}\tregistered by {env.registered_by} on "
              f"{env.registered_on}")
    return 0


def _check(args: argparse.Namespace) -> int:
    reg = registry.load(registry.default_path())
    env = reg.get(args.id)
    creds = connection.credentials(env, reg.env_file(env.id))
    conn = connection.open_connection(env, creds, CONNECT)
    try:
        cursor = conn.cursor()
        connection.check_fingerprint(env, cursor)
        cursor.close()
    except connection.FingerprintMismatch as exc:
        print(f"epl: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    print(f"{env.id}: the fingerprint matches the registry")
    return 0


def _client_init(args: argparse.Namespace) -> int:
    if not CLIENT_ID.match(args.client_id):
        return _err("a client id is a lowercase slug of letters, digits and dashes, such as lake-county-fl")
    reg = registry.load(registry.default_path())
    env = reg.get(args.environment)
    if env.system != "epl":
        return _err(f"--environment must name an EPL environment; {env.id} is {env.system}")
    legacy = [reg.get(e) for e in args.legacy or []]
    for item in legacy:
        if item.system == "epl":
            return _err(f"--legacy must name a legacy environment; {item.id} is an EPL environment")
    root = Path(args.root).resolve()
    record = root / "clients" / args.client_id / "record"
    binding_path = record / "client.json"
    if binding_path.is_file():
        binding = json.loads(binding_path.read_text())
        bound = binding.get("environment_id")
        if bound != env.id:
            return _err(f"client {args.client_id} is already bound to {bound!r}; rebinding is not available in R1")
        known = list(binding.get("legacy_environments", []))
        added = [e.id for e in legacy if e.id not in known]
        if added:
            binding["legacy_environments"] = known + added
            binding_path.write_text(json.dumps(binding, indent=2) + "\n")
            print(f"client {args.client_id}: added legacy environment(s) {', '.join(added)}")
        else:
            print(f"client {args.client_id} is already bound to {env.id}")
        return 0
    output_root = env.output_root.format(client_id=args.client_id)
    lib = library.load()
    record.mkdir(parents=True, exist_ok=True)
    (root / output_root).mkdir(parents=True, exist_ok=True)
    binding = {
        "client_id": args.client_id,
        "environment_id": env.id,
        "environment_kind": env.kind,
        "legacy_environments": [e.id for e in legacy],
        "output_root": output_root,
        "library": {"plugin_version": importlib.metadata.version("epl-delivery"), "queries_version": lib.version,
                    "queries_manifest_sha256": lib.manifest_sha256()},
        "created_at": datetime.now(UTC).isoformat(),
        "created_by": getpass.getuser(),
    }
    binding_path.write_text(json.dumps(binding, indent=2) + "\n")
    print(f"client {args.client_id} bound to {env.id}; record {record}, output {root / output_root}")
    return 0


def add_parsers(top: argparse._SubParsersAction) -> None:
    env = top.add_parser("env", help="environments in the registry").add_subparsers(dest="command", required=True)
    p = env.add_parser("register", help="register an environment, as a person")
    p.add_argument("--id", required=True)
    p.add_argument("--system", choices=[s.value for s in registry.System], default="epl")
    p.add_argument("--marker", help="for a legacy system, a table its database must have (default: the system's)")
    p.add_argument("--purpose", choices=["build", "baseline"], default="build",
                   help="baseline: a clean EPL sandbox whose configuration is the A&D reference; never written to")
    p.add_argument("--kind", choices=[k.value for k in registry.Kind], required=True)
    p.add_argument("--env-file", required=True, help="the gitignored .env holding this environment's SQL user")
    p.add_argument("--server", help="host,port (default: SQLCMD_SERVER and SQLCMD_PORT in the .env)")
    p.add_argument("--database", help="database (default: SQLCMD_DATABASE in the .env)")
    p.add_argument("--by", required=True, help="the name of the person registering")
    p.add_argument("--changed-by-login", help="the application user (a login in USERS) recorded as the author of "
                   "every change epl-config makes here; needed before a catalog write runs")
    p.set_defaults(run=_register, needs_record=False)
    p = env.add_parser("list", help="list registered environments")
    p.set_defaults(run=_list, needs_record=False)
    p = env.add_parser("check", help="check an environment's fingerprint")
    p.add_argument("id")
    p.set_defaults(run=_check, needs_record=False)
    client = top.add_parser("client", help="client records").add_subparsers(dest="command", required=True)
    p = client.add_parser("init", help="create a client record bound to one environment")
    p.add_argument("client_id")
    p.add_argument("--environment", required=True)
    p.add_argument("--legacy", action="append", help="a registered legacy environment to bind; repeatable")
    p.add_argument("--root", default=".", help="the folder that holds clients/ (default: the current folder)")
    p.set_defaults(run=_client_init, needs_record=False)


ERRORS = (registry.RegistryError, connection.ConnectionRefused, library.LibraryError)
