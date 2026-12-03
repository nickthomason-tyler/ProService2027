"""Export a clean EPL sandbox's configuration as baseline records (D33, D34; docs/evidence/phase-9).

The reads below are fixed server code, like a legacy adapter's: each is lexer-checked and run in a
transaction that is always rolled back (`ReadSession.fixed_read`), against an environment registered with
`--purpose baseline`. They name only configuration tables on the ad hoc allowlist, never `LASTCHANGEDBY`, and
every column is proven by the schema notes. The rows stay in this process: only the mapped records, which
hold no row ids, are written, under `data/baseline/<EnerGov build>/`.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from ..db import allowlist, connection, registry
from ..db.reads import ReadSession
from .build import Built, build

BASELINE_ROOT = Path(__file__).resolve().parents[3] / "data" / "baseline"
MAX_ROWS = 200_000
TOOL_VERSION = "1"

_PAIR_LAYOUTS = (
    "(SELECT CUSTOMFIELDLAYOUTID FROM PMPERMITTYPEWORKCLASS "
    "UNION SELECT ONLINECUSTOMFIELDLAYOUTID FROM PMPERMITTYPEWORKCLASS)"
)

READS: dict[str, str] = {
    "statuses": "SELECT PMPERMITSTATUSID AS id, NAME AS name FROM PMPERMITSTATUS",
    "permit_types": (
        "SELECT PMPERMITTYPEID AS id, NAME AS name, PERMITPREFIX AS prefix, DAYSUNTILEXPIRE AS days, "
        "UNLIMITED AS unlimited, DAYSUNTILEXPIREFROMLASTINSPECT AS days_last_inspection, "
        "ALLOWINTERNETSUBMISSION AS online, DEFAULTPMPERMITSTATUSID AS status, "
        "DEFAULTWEBPMPERMITSTATUSID AS online_status FROM PMPERMITTYPE"
    ),
    "work_classes": "SELECT PMPERMITWORKCLASSID AS id, NAME AS name FROM PMPERMITWORKCLASS",
    "pairs": (
        "SELECT PMPERMITTYPEID AS type, PMPERMITWORKCLASSID AS work_class, WFTEMPLATEID AS workflow, "
        "CUSTOMFIELDLAYOUTID AS layout, CAFEETEMPLATEID AS fee_template, ONLINECUSTOMFIELDLAYOUTID AS online_layout, "
        "INTERNETFLAG AS online, ISCAPADDRESSREQUIRED AS address_required, "
        "RENEWALFEETEMPLATEID AS renewal_fee_template, ISACTIVE AS active FROM PMPERMITTYPEWORKCLASS"
    ),
    "workflows": "SELECT WFTEMPLATEID AS id, NAME AS name, WFENTITYID AS entity FROM WFTEMPLATE",
    "steps": (
        "SELECT s.WFTEMPLATESTEPID AS id, s.WFTEMPLATEID AS workflow, s.PRIORITYORDER AS priority, "
        "s.SORTORDER AS sort, p.NAME AS name FROM WFTEMPLATESTEP s JOIN WFSTEP p ON p.WFSTEPID = s.WFSTEPID"
    ),
    "actions": (
        "SELECT a.WFTEMPLATESTEPID AS step, a.PRIORITYORDER AS priority, a.SORTORDER AS sort, "
        "a.AUTORECEIVE AS auto_receive, a.AUTOFILL AS auto_fill, w.NAME AS name, t.NAME AS action_type, "
        "w.IMINSPECTIONTYPEID AS inspection_type, w.PLSUBMITTALTYPEID AS review_type, "
        "w.PMPERMITTYPEID AS permit_type, w.PMPERMITWORKCLASSID AS work_class "
        "FROM WFTEMPLATESTEPACTION a JOIN WFACTION w ON w.WFACTIONID = a.WFACTIONID "
        "JOIN WFACTIONTYPE t ON t.WFACTIONTYPEID = w.WFACTIONTYPEID"
    ),
    "fee_templates": "SELECT CAFEETEMPLATEID AS id, CAFEETEMPLATENAME AS name FROM CAFEETEMPLATE",
    "fees": (
        "SELECT f.CAFEETEMPLATEID AS fee_template, f.FEEORDER AS sort_order, f.FEENAME AS name, "
        "c.NAME AS library_name, t.NAME AS fee_type, s.AMOUNT AS amount, s.MINIMUMAMOUNT AS minimum, "
        "s.MAXIMUMAMOUNT AS maximum, f.ISHIDDEN AS hidden, f.ISONLINE AS online, "
        "(SELECT COUNT(*) FROM CAFEESETUP x WHERE x.CAFEEID = c.CAFEEID) AS setups "
        "FROM CAFEETEMPLATEFEE f JOIN CAFEE c ON c.CAFEEID = f.CAFEEID "
        "JOIN CACOMPUTATIONTYPE t ON t.CACOMPUTATIONTYPEID = c.CACOMPUTATIONTYPEID "
        "LEFT JOIN CAFEESETUP s ON s.CAFEEID = c.CAFEEID"
    ),
    "layouts": (
        "SELECT GCUSTOMFIELDLAYOUTS AS id, SNAME AS name FROM CUSTOMFIELDLAYOUT "
        f"WHERE GCUSTOMFIELDLAYOUTS IN {_PAIR_LAYOUTS}"
    ),
    "controls": (
        "SELECT o.GCUSTOMFIELD AS id, o.FKGCUSTOMFIELDLAYOUT AS layout, o.FKGPARENTCONTROL AS parent, "
        "ct.SNAME AS control, o.SLABEL AS label, o.IPOSITION AS position, o.BISREQUIRED AS required, "
        "o.SDEFAULTVALUE AS default_value, o.SFIELDTIP AS tip, o.BISINTABCONTROL AS in_table, "
        "o.FKGCUSTOMFIELD AS field, f.SFIELDNAME AS field_name, ft.SNAME AS field_type "
        "FROM CUSTOMFIELDOBJECT o "
        "JOIN CUSTOMFIELDLAYOUTCONTROLTYPE ct ON ct.ICUSTOMFIELDLAYOUTCONTROLTYPE = o.FKCUSTOMFIELDLAYOUTCONTROLTYPE "
        "LEFT JOIN CUSTOMFIELD f ON f.GCUSTOMFIELD = o.FKGCUSTOMFIELD "
        "LEFT JOIN CUSTOMFIELDTYPE ft ON ft.ICUSTOMFIELDTYPE = f.FKICUSTOMFIELDTYPE "
        f"WHERE o.FKGCUSTOMFIELDLAYOUT IN {_PAIR_LAYOUTS}"
    ),
    "pick_list_values": (
        "SELECT p.FKGCUSTOMFIELD AS field, i.SVALUE AS value, i.IORDER AS sort_order, i.ISRETIRE AS retired "
        "FROM CUSTOMFIELDPICKLIST p "
        "JOIN CUSTOMFIELDPICKLISTITEM i ON i.FKGCUSTOMFIELDPICKLIST = p.GCUSTOMFIELDPICKLIST "
        "WHERE p.FKGCUSTOMFIELD IN (SELECT o.FKGCUSTOMFIELD FROM CUSTOMFIELDOBJECT o "
        f"WHERE o.FKGCUSTOMFIELDLAYOUT IN {_PAIR_LAYOUTS})"
    ),
    "inspection_types": (
        "SELECT IMINSPECTIONTYPEID AS id, NAME AS name, DESCRIPTION AS description FROM IMINSPECTIONTYPE"
    ),
    "review_types": (
        "SELECT PLSUBMITTALTYPEID AS id, TYPENAME AS name, DESCRIPTION AS description FROM PLSUBMITTALTYPE"
    ),
    "review_bridge": (
        "SELECT x.PLSUBMITTALTYPEID AS review_type, r.NAME AS name, x.PRIORITY AS priority, x.AUTOADD AS auto_add "
        "FROM PLSUBMITTALTYPEITEMREVIEWTYPEX x JOIN PLITEMREVIEWTYPE r ON r.PLITEMREVIEWTYPEID = x.PLITEMREVIEWTYPEID"
    ),
}
RELEASE = (
    "SELECT TOP (1) VERSIONCHANGEDTO AS version, CHANGEDATE AS changed FROM RELEASEHISTORY ORDER BY CHANGEDATE DESC"
)
BUILD = re.compile(r"^\d+(\.\d+){1,5}$")


class ExportError(Exception):
    pass


def _rows(session: Any, sql: str) -> list[dict[str, Any]]:
    columns, rows = session.fixed_read(sql, MAX_ROWS)
    out = []
    for row in rows:
        out.append({c: _plain(v) for c, v in zip(columns, row, strict=True)})
    return out


def _plain(value: Any) -> Any:
    return str(value) if value is not None and type(value).__name__ in ("UUID", "Decimal") else value


def extract(session: Any) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    """Run every fixed read. Returns the EnerGov build and the rows keyed by read id."""
    release = _rows(session, RELEASE)
    if not release or not BUILD.match(str(release[0]["version"]).strip()):
        raise ExportError("the environment's EnerGov build could not be read, so the export has no version")
    return str(release[0]["version"]).strip(), {key: _rows(session, sql) for key, sql in READS.items()}


def write(built: Built, root: Path, *, environment: str, build_version: str, captured: date) -> Path:
    """Write the records for one build under `root/<build>/`, replacing an earlier export of that build."""
    folder = Path(root) / build_version
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.glob("*.json"):
        stale.unlink()
    files: dict[str, str] = {}
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for item in built.items:
        by_kind.setdefault(item["kind"], []).append(item)
    for kind, items in sorted(by_kind.items()):
        files[f"{kind}.json"] = _dump(folder / f"{kind}.json", sorted(items, key=lambda i: i["id"]))
    skipped = [{"kind": s.kind, "name": s.name, "reason": s.reason[:400]}
               for s in sorted(built.skipped, key=lambda s: (s.kind, s.name, s.reason))]
    files["skipped.json"] = _dump(folder / "skipped.json", skipped)
    manifest = {
        "build": build_version, "environment": environment, "captured": captured.isoformat(),
        "exported_at": datetime.now(UTC).replace(microsecond=0).isoformat(), "tool_version": TOOL_VERSION,
        "counts": dict(sorted(Counter(built.counts).items())), "skipped": len(built.skipped),
        "reads": sorted(READS), "files": files,
    }
    _dump(folder / "manifest.json", manifest)
    return folder


def _dump(path: Path, data: Any) -> str:
    text = json.dumps(data, indent=1, ensure_ascii=False, sort_keys=False) + "\n"
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def export(env_id: str, root: Path | None = None, *, reg: registry.Registry | None = None,
           connect: connection.Connect | None = None, today: date | None = None) -> tuple[Path, Built]:
    """Read the registered baseline environment and write its records. Only a `purpose: baseline` sandbox."""
    reg = reg or registry.load()
    env = reg.get(env_id)
    if env.purpose != "baseline" or env.system != "epl" or env.kind != "sandbox":
        raise ExportError(f"{env_id} is not registered as a baseline sandbox (--purpose baseline)")
    conn = connection.open_connection(env, connection.credentials(env, reg.env_file(env.id)), connect)
    try:
        cursor = conn.cursor()
        connection.check_fingerprint(env, cursor)
        cursor.close()
        session = ReadSession(conn, env.id, allowlist.load(), row_budget=0)  # fixed reads do not spend it
        version, raw = extract(session)
    finally:
        conn.close()
    captured = today or date.today()
    built = build(raw, environment=env.id, build=version, captured=captured)
    folder = write(built, Path(root) if root else BASELINE_ROOT, environment=env.id, build_version=version,
                   captured=captured)
    return folder, built


def read_ids() -> list[str]:
    return sorted(READS)


Reader = Callable[[str], Any]
