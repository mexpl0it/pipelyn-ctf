"""The starting state of a Pipelyn instance: Brouwerij Hoppa and a second tenant.

Every secret and flag comes from the environment (.env), so every instance differs.
Ids are derived from SEED_SECRET, so they stay the same across a lab reset.
"""
import base64
import hashlib
import json
import sqlite3

from app import audit
from app.clock import days_ago
from app.config import settings
from app.ids import seeded_id
from app.agent_auth import agent_id_for, public_key_from_seed
from app.roles import ROLE_CAPS
from app.seed_ci import seed_ci
from app.security import keys
from app.security.passwords import hash_password

TENANTS = {"hoppa": "Brouwerij Hoppa", "kade": "Kade Logistiek"}
WORKSPACES = [("hoppa", "marketing", "Marketing"), ("hoppa", "finance", "Finance"), ("hoppa", "hr", "HR"), ("kade", "ops", "Operations")]
# email, tenant, name, password env var (None = service account), {workspace: role}
USERS = [
    ("mila@hoppa.ctf", "hoppa", "Mila de Vries", "MILA_PASSWORD", {"marketing": "Builder"}),
    ("ravi@hoppa.ctf", "hoppa", "Ravi Ramdin", "STAFF_PASSWORD", {"hr": "Builder"}),
    ("jasper@hoppa.ctf", "hoppa", "Jasper Kuipers", "STAFF_PASSWORD", {"marketing": "Owner", "finance": "Owner", "hr": "Owner"}),
    ("ops-bootstrap@hoppa.ctf", "hoppa", "ops-bootstrap", None, {"marketing": "Admin", "finance": "Admin", "hr": "Admin"}),
    ("noor@kade.ctf", "kade", "Noor Bakker", "STAFF_PASSWORD", {"ops": "Owner"}),
]


def tid(slug: str) -> str:
    return seeded_id("ten", slug)


def wsid(tenant: str, slug: str) -> str:
    return seeded_id("ws", f"{tenant}/{slug}")


def uid(email: str) -> str:
    return seeded_id("usr", email)


def seed_if_empty(conn: sqlite3.Connection) -> None:
    conn.execute("BEGIN IMMEDIATE")
    try:
        if conn.execute("SELECT 1 FROM tenants LIMIT 1").fetchone() is None:
            seed(conn)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def seed(conn: sqlite3.Connection) -> None:
    env = settings.env
    for slug, name in TENANTS.items():
        conn.execute("INSERT INTO tenants (id, slug, name) VALUES (?,?,?)", (tid(slug), slug, name))
    for tenant, slug, name in WORKSPACES:
        conn.execute(
            "INSERT INTO workspaces (id, tenant_id, slug, name) VALUES (?,?,?,?)", (wsid(tenant, slug), tid(tenant), slug, name)
        )
    for email, tenant, name, pw_var, roles in USERS:
        pw_hash = hash_password(env[pw_var]) if pw_var else None
        conn.execute(
            "INSERT INTO users (id, tenant_id, email, name, password_hash, is_service) VALUES (?,?,?,?,?,?)",
            (uid(email), tid(tenant), email, name, pw_hash, 0 if pw_var else 1),
        )
        for ws, role in roles.items():
            conn.execute(
                "INSERT INTO memberships (user_id, workspace_id, role) VALUES (?,?,?)", (uid(email), wsid(tenant, ws), role)
            )
    _seed_keys(conn, env)
    _seed_connections(conn, env)
    _seed_pipelines(conn, env)
    _seed_history(conn)
    _seed_admissions(conn, env)
    _seed_compute(conn, env)
    seed_ci(conn)


def _insert_key(conn, *, name: str, email: str, plaintext: str, grants: list[dict], created_at: str,
                last_used_at: str | None = None) -> None:
    prefix, digest = keys.parse(plaintext)
    conn.execute(
        """INSERT INTO api_keys (id, tenant_id, user_id, name, prefix, key_hash, grants_json, created_at, last_used_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (seeded_id("key", name), tid("hoppa"), uid(email), name, prefix, digest, json.dumps(grants), created_at, last_used_at),
    )


def _seed_keys(conn: sqlite3.Connection, env: dict) -> None:
    _insert_key(
        conn,
        name="finance-reporting",
        email="mila@hoppa.ctf",
        plaintext=env["MILA_OLD_KEY"],
        grants=[{"workspace": wsid("hoppa", "finance"), "caps": ["pipelines.read", "runs.read"]}],
        created_at="2026-09-02T09:14:00Z",
        last_used_at="2026-10-31T05:00:12Z",
    )
    admin_caps = sorted(ROLE_CAPS["Admin"])
    _insert_key(
        conn,
        name="bootstrap",
        email="ops-bootstrap@hoppa.ctf",
        plaintext=env["ADMIN_API_KEY"],
        grants=[{"workspace": wsid("hoppa", ws), "caps": admin_caps} for ws in ("marketing", "finance", "hr")],
        created_at="2026-03-11T08:00:00Z",
    )


def _seed_history(conn: sqlite3.Connection) -> None:
    hoppa = tid("hoppa")
    audit.record(
        conn, tenant_id=hoppa, workspace_id=wsid("hoppa", "finance"), actor="jasper@hoppa.ctf", action="member.removed",
        target="mila@hoppa.ctf", detail={"role": "Builder"}, at="2026-11-14T10:02:00Z",
    )
    audit.record(
        conn, tenant_id=hoppa, workspace_id=wsid("hoppa", "marketing"), actor="jasper@hoppa.ctf", action="member.added",
        target="mila@hoppa.ctf", detail={"role": "Builder"}, at="2026-11-14T10:03:00Z",
    )


# name, tenant, workspace, type, config, secret env var, shared with
CONNECTIONS = [
    ("hr-sftp", "hoppa", "hr", "sftp", {"host": "sftp", "port": 22, "username": "hr", "basePath": "/upload"},
     "HR_SFTP_PASSWORD", ["marketing"]),
    ("crm-prod", "hoppa", "finance", "rest", {"baseUrl": "http://crm:8080", "auth": "header", "headerName": "X-Api-Key"},
     "CRM_PROD_KEY", ["marketing", "hr"]),
    ("crm-sandbox", "hoppa", "marketing", "rest", {"baseUrl": "http://crm:8080/sandbox", "auth": "bearer"},
     "CRM_SANDBOX_TOKEN", []),
    ("lake", "hoppa", "marketing", "delta", {"root": "/lake/marketing"}, None, []),
    ("fleet-api", "kade", "ops", "rest", {"baseUrl": "http://crm:8080/sandbox", "auth": "bearer"}, "CRM_SANDBOX_TOKEN", []),
]


def _seed_connections(conn: sqlite3.Connection, env: dict) -> None:
    for name, tenant, ws, ctype, config, secret_var, shared in CONNECTIONS:
        conn.execute(
            """INSERT INTO connections (id, tenant_id, workspace_id, name, type, config_json, secret, shared_with_json, created_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (seeded_id("con", name), tid(tenant), wsid(tenant, ws), name, ctype, json.dumps(config),
             env[secret_var] if secret_var else None, json.dumps([wsid(tenant, w) for w in shared]), "2026-03-12T09:00:00Z"),
        )


def _pipeline(conn, *, tenant: str, ws: str, name: str, description: str, steps: list, created_by: str) -> str:
    pid = seeded_id("pl", f"{tenant}/{ws}/{name}")
    conn.execute(
        "INSERT INTO pipelines (id, workspace_id, name, description, steps_json, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
        (pid, wsid(tenant, ws), name, description, json.dumps(steps), created_by, "2026-04-01T09:00:00Z"),
    )
    return pid


def _schedule(conn, *, pid: str, name: str, cron: str, notes: str = "", last_run_at: str | None = None) -> str:
    sid = seeded_id("sch", name)
    conn.execute(
        "INSERT INTO schedules (id, pipeline_id, cron, status, notes, last_run_at, created_at) VALUES (?,?,?,?,?,?,?)",
        (sid, pid, cron, "active", notes, last_run_at, "2026-04-01T09:05:00Z"),
    )
    return sid


def _run(conn, *, pid: str, tenant: str, ws: str, n: int, at: str, result: dict, trigger: str = "schedule",
         schedule_id: str | None = None) -> None:
    conn.execute(
        """INSERT INTO runs (id, pipeline_id, workspace_id, schedule_id, trigger, status, started_at, finished_at, result_json)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (seeded_id("run", f"{pid}/{n}"), pid, wsid(tenant, ws), schedule_id, trigger, "succeeded", at, at, json.dumps(result)),
    )


def _seed_pipelines(conn: sqlite3.Connection, env: dict) -> None:
    campaign = _pipeline(
        conn, tenant="hoppa", ws="marketing", name="campaign-weekly", created_by="mila@hoppa.ctf",
        description="Newsletter segment from the CRM into the marketing lake.",
        steps=[
            {"type": "source", "connection": "crm-prod", "locator": "/customers?segment=newsletter"},
            {"type": "sql", "sql": "SELECT email, segment, city FROM input WHERE opted_in"},
            {"type": "sink", "connection": "lake", "locator": "campaigns/weekly"},
        ],
    )
    sid = _schedule(conn, pid=campaign, name="campaign-weekly", cron="0 6 * * 1", last_run_at=days_ago(2, 6))
    for n, d in enumerate((2, 9, 16)):
        _run(conn, pid=campaign, tenant="hoppa", ws="marketing", n=n, at=days_ago(d, 6), result={"rows": 1840 + n * 7, "steps": 3},
             schedule_id=sid)

    report = _pipeline(
        conn, tenant="hoppa", ws="marketing", name="hr-weekly-report", created_by="mila@hoppa.ctf",
        description="Headcount report that HR drops on the shared SFTP every Friday.",
        steps=[{"type": "source", "connection": "hr-sftp", "locator": "weekly-report.csv"}],
    )
    _run(conn, pid=report, tenant="hoppa", ws="marketing", n=0, at=days_ago(5, 9), result={"rows": 1, "steps": 1}, trigger="manual")

    close = _pipeline(
        conn, tenant="hoppa", ws="finance", name="month-end-close", created_by="jasper@hoppa.ctf",
        description="Invoices and payments from the CRM, reconciled for the month-end close.",
        steps=[
            {"type": "source", "connection": "crm-prod", "locator": "/invoices?period=last-month"},
            {"type": "sql", "sql": "SELECT period, SUM(amount) AS revenue FROM input GROUP BY period"},
            {"type": "sink", "connection": "crm-prod", "locator": "/ledger/close"},
        ],
    )
    for n, d in enumerate((153, 122, 92, 61, 31)):
        _run(conn, pid=close, tenant="hoppa", ws="finance", n=n, at=days_ago(d, 4), trigger="manual",
             result={"rows": 11 + n, "steps": 3, "signoff": "approved"})
    _run(conn, pid=close, tenant="hoppa", ws="finance", n=9, at=days_ago(1, 4), trigger="manual",
         result={"rows": 12, "steps": 3, "signoff": env["FLAG_02"]})

    payroll = _pipeline(
        conn, tenant="hoppa", ws="hr", name="payroll", created_by="ravi@hoppa.ctf",
        description="Nightly payroll export from the HR timesheets.",
        steps=[
            {"type": "source", "connection": "hr-sftp", "locator": "timesheets/latest.csv"},
            {"type": "sql", "sql": "SELECT employee_id, SUM(hours) AS hours FROM input GROUP BY employee_id"},
        ],
    )
    sid = _schedule(
        conn, pid=payroll, name="payroll", cron="0 2 * * *", last_run_at=days_ago(1, 2),
        notes=f"Nightly payroll export. Do not pause during month close. Change ref {env['FLAG_04']}",
    )
    for n in range(14):
        _run(conn, pid=payroll, tenant="hoppa", ws="hr", n=n, at=days_ago(14 - n, 2), result={"rows": 214 + n % 3, "steps": 2},
             schedule_id=sid)

    fleet = _pipeline(
        conn, tenant="kade", ws="ops", name="fleet-sync", created_by="noor@kade.ctf",
        description="Vehicle positions into the planning system.",
        steps=[{"type": "source", "connection": "fleet-api", "locator": "/vehicles"}],
    )
    _schedule(conn, pid=fleet, name="fleet-sync", cron="*/15 * * * *", last_run_at=days_ago(0.01))


def _seed_admissions(conn: sqlite3.Connection, env: dict) -> None:
    rows = [
        ("hoppa", "SUP-2291", "support-oncall", "hr:read connections:read", days_ago(-6, 18),
         f"Break-glass access for the payroll migration. Approval ref {env['FLAG_06']}"),
        ("hoppa", "SUP-2264", "support-oncall", "marketing:read", days_ago(12, 18),
         "Look into the failed campaign-weekly runs."),
        ("kade", "SUP-2302", "support-oncall", "ops:read", days_ago(-3, 18),
         "Agent enrollment fails behind the customer's proxy."),
    ]
    for tenant, ticket, granted_to, scope, expires_at, note in rows:
        conn.execute(
            "INSERT INTO support_admissions (id, tenant_id, ticket, granted_to, scope, expires_at, note) VALUES (?,?,?,?,?,?,?)",
            (seeded_id("adm", ticket), tid(tenant), ticket, granted_to, scope, expires_at, note),
        )


# name, tenant, workspace, description, enrollment, created_by, days ago
POOLS = [
    ("hr-onprem", "hoppa", "hr", "HR server in the brewery office: payroll and timesheet exports.", "locked",
     "jasper@hoppa.ctf", 41),
    ("taproom-pos", "hoppa", "marketing", "Point-of-sale server in the taproom.", "open", "jasper@hoppa.ctf", 63),
    ("depot-edge", "kade", "ops", "Edge box in the Rotterdam depot.", "open", "noor@kade.ctf", 22),
]


def agent_hr_seed(token: str) -> bytes:
    """Private key seed of agent-hr: derived from its enrollment token, so a lab reset keeps it enrolled."""
    return hashlib.sha256(f"pipelyn-agent:{token}".encode()).digest()


def _seed_compute(conn: sqlite3.Connection, env: dict) -> None:
    for name, tenant, ws, description, enrollment, by, age in POOLS:
        conn.execute(
            """INSERT INTO pools (id, tenant_id, workspace_id, name, description, enrollment, created_by, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (seeded_id("pool", name), tid(tenant), wsid(tenant, ws), name, description, enrollment, by, days_ago(age, 10)),
        )
    agents = [
        ("hr-onprem", "hoppa", "hr-srv-01", agent_hr_seed(env["AGENT_HR_ENROLL_TOKEN"]), 41, None),
        ("taproom-pos", "hoppa", "taproom-01", hashlib.sha256(f"taproom:{settings.seed_secret}".encode()).digest(), 63, 3),
        ("depot-edge", "kade", "depot-01", hashlib.sha256(f"depot:{settings.seed_secret}".encode()).digest(), 22, 0.01),
    ]
    for pool, tenant, name, key_seed, age, seen in agents:
        public = public_key_from_seed(key_seed)
        conn.execute(
            """INSERT INTO agents (id, tenant_id, pool_id, name, public_key, version, enrolled_at, last_seen_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (agent_id_for(public), tid(tenant), seeded_id("pool", pool), name, base64.b64encode(public).decode(), "1.9.2",
             days_ago(age, 10), days_ago(seen) if seen is not None else None),
        )
    # Noor's canvas on the depot's edge box (tenant kade).
    kade_session = seeded_id("cvs", "depot")
    conn.execute(
        "INSERT INTO canvas_sessions (id, tenant_id, workspace_id, pool_id, opened_by, opened_at) VALUES (?,?,?,?,?,?)",
        (kade_session, tid("kade"), wsid("kade", "ops"), seeded_id("pool", "depot-edge"), uid("noor@kade.ctf"), days_ago(0)),
    )
    conn.execute(
        "INSERT INTO canvas_edits (session_id, sql, at) VALUES (?,?,?)",
        (kade_session, "SELECT vehicle, MAX(seen_at) AS last_seen FROM positions GROUP BY vehicle", days_ago(0)),
    )
    hr_agent = agent_id_for(public_key_from_seed(agent_hr_seed(env["AGENT_HR_ENROLL_TOKEN"])))
    exports = [
        ({"pipeline": "headcount-weekly", "inputPath": "/srv/hr/inbox/headcount.csv",
          "sink": {"type": "rest", "url": "http://reports.hoppa.internal/ingest/headcount"}}, 7, 214),
        ({"pipeline": "timesheets-weekly", "inputPath": "/srv/hr/inbox/timesheets.csv", "secretRefs": ["hr-sftp"],
          "sink": {"type": "rest", "url": "http://reports.hoppa.internal/ingest/timesheets"}}, 4, 1268),
        ({"pipeline": "headcount-weekly", "inputPath": "/srv/hr/inbox/headcount.csv",
          "sink": {"type": "rest", "url": "http://reports.hoppa.internal/ingest/headcount"}}, 0.5, 216),
    ]
    for n, (spec, age, rows) in enumerate(exports):
        at = days_ago(age, 6)
        conn.execute(
            """INSERT INTO jobs (id, tenant_id, workspace_id, pool_id, spec_json, status, submitted_by, submitted_at,
                                 agent_id, leased_at, finished_at, result_json)
               VALUES (?,?,?,?,?,'done',?,?,?,?,?,?)""",
            (seeded_id("job", f"hr-{n}"), tid("hoppa"), wsid("hoppa", "hr"), seeded_id("pool", "hr-onprem"),
             json.dumps(spec), "jasper@hoppa.ctf", at, hr_agent, at, at,
             json.dumps({"rows": rows, "sink": {"status": 202}, "log": [f"read {rows} rows", "delivered to sink: HTTP 202"]})),
        )
