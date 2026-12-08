"""Repository layer: all SQL data access, scoped by tenant.

Every function that reads or writes business data takes a ``tenant_id`` so
that data from one tenant can never leak into another (multi-tenancy).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import auth
from .db import get_connection, transaction

# ---------------------------------------------------------------------------
# Tenants
# ---------------------------------------------------------------------------

def create_tenant(name: str, slug: str, plan: str = "free") -> int:
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO tenants (name, slug, plan, created_at) VALUES (?, ?, ?, ?)",
            (name, slug, plan, auth.iso(auth.utcnow())),
        )
        return cur.lastrowid


def get_tenant(tenant_id: int) -> sqlite3.Row | None:
    conn = get_connection()
    return conn.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()


def get_tenant_by_slug(slug: str) -> sqlite3.Row | None:
    conn = get_connection()
    return conn.execute("SELECT * FROM tenants WHERE slug = ?", (slug,)).fetchone()


def list_tenants() -> list[sqlite3.Row]:
    conn = get_connection()
    return conn.execute("SELECT * FROM tenants ORDER BY id").fetchall()


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

def create_user(tenant_id: int, email: str, password: str, full_name: str,
                role: str = "member") -> int:
    with transaction() as conn:
        cur = conn.execute(
            """INSERT INTO users (tenant_id, email, password_hash, full_name, role, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (tenant_id, email.lower(), auth.hash_password(password), full_name,
             role, auth.iso(auth.utcnow())),
        )
        return cur.lastrowid


def get_user_by_email(tenant_id: int, email: str) -> sqlite3.Row | None:
    conn = get_connection()
    return conn.execute(
        "SELECT * FROM users WHERE tenant_id = ? AND email = ?",
        (tenant_id, email.lower()),
    ).fetchone()


def get_user(user_id: int) -> sqlite3.Row | None:
    conn = get_connection()
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def list_users(tenant_id: int) -> list[sqlite3.Row]:
    conn = get_connection()
    return conn.execute(
        "SELECT * FROM users WHERE tenant_id = ? ORDER BY id", (tenant_id,)
    ).fetchall()


def authenticate(tenant_id: int, email: str, password: str) -> sqlite3.Row | None:
    user = get_user_by_email(tenant_id, email)
    if user and auth.verify_password(password, user["password_hash"]):
        return user
    return None


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------

def create_session(user_id: int, tenant_id: int) -> str:
    token = auth.new_token()
    with transaction() as conn:
        conn.execute(
            """INSERT INTO sessions (token, user_id, tenant_id, created_at, expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (token, user_id, tenant_id, auth.iso(auth.utcnow()), auth.session_expiry()),
        )
    return token


def get_session(token: str) -> sqlite3.Row | None:
    conn = get_connection()
    row = conn.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
    if row is None:
        return None
    if row["expires_at"] < auth.iso(auth.utcnow()):
        delete_session(token)
        return None
    return row


def delete_session(token: str) -> None:
    with transaction() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def _rows(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    return get_connection().execute(sql, params).fetchall()


def _one(sql: str, params: tuple = ()) -> sqlite3.Row | None:
    return get_connection().execute(sql, params).fetchone()


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------

def create_company(tenant_id: int, name: str, domain: str = "",
                   industry: str = "") -> int:
    with transaction() as conn:
        cur = conn.execute(
            """INSERT INTO companies (tenant_id, name, domain, industry, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (tenant_id, name, domain, industry, auth.iso(auth.utcnow())),
        )
        return cur.lastrowid


def list_companies(tenant_id: int) -> list[sqlite3.Row]:
    return _rows(
        "SELECT * FROM companies WHERE tenant_id = ? ORDER BY name", (tenant_id,)
    )


def get_company(tenant_id: int, company_id: int) -> sqlite3.Row | None:
    return _one(
        "SELECT * FROM companies WHERE tenant_id = ? AND id = ?",
        (tenant_id, company_id),
    )


def delete_company(tenant_id: int, company_id: int) -> None:
    with transaction() as conn:
        conn.execute(
            "DELETE FROM companies WHERE tenant_id = ? AND id = ?",
            (tenant_id, company_id),
        )


# ---------------------------------------------------------------------------
# Contacts
# ---------------------------------------------------------------------------

def create_contact(tenant_id: int, first_name: str, last_name: str = "",
                   email: str = "", phone: str = "", title: str = "",
                   status: str = "lead", company_id: int | None = None) -> int:
    with transaction() as conn:
        cur = conn.execute(
            """INSERT INTO contacts
               (tenant_id, company_id, first_name, last_name, email, phone, title, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tenant_id, company_id, first_name, last_name, email, phone, title,
             status, auth.iso(auth.utcnow())),
        )
        return cur.lastrowid


def list_contacts(tenant_id: int, search: str = "") -> list[sqlite3.Row]:
    if search:
        like = f"%{search}%"
        return _rows(
            """SELECT c.*, co.name AS company_name
               FROM contacts c LEFT JOIN companies co ON co.id = c.company_id
               WHERE c.tenant_id = ?
                 AND (c.first_name LIKE ? OR c.last_name LIKE ? OR c.email LIKE ?)
               ORDER BY c.created_at DESC""",
            (tenant_id, like, like, like),
        )
    return _rows(
        """SELECT c.*, co.name AS company_name
           FROM contacts c LEFT JOIN companies co ON co.id = c.company_id
           WHERE c.tenant_id = ? ORDER BY c.created_at DESC""",
        (tenant_id,),
    )


def get_contact(tenant_id: int, contact_id: int) -> sqlite3.Row | None:
    return _one(
        "SELECT * FROM contacts WHERE tenant_id = ? AND id = ?",
        (tenant_id, contact_id),
    )


def update_contact(tenant_id: int, contact_id: int, **fields: Any) -> None:
    allowed = {"first_name", "last_name", "email", "phone", "title", "status",
               "company_id"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    assignments = ", ".join(f"{k} = ?" for k in updates)
    params = list(updates.values()) + [tenant_id, contact_id]
    with transaction() as conn:
        conn.execute(
            f"UPDATE contacts SET {assignments} WHERE tenant_id = ? AND id = ?",
            params,
        )


def delete_contact(tenant_id: int, contact_id: int) -> None:
    with transaction() as conn:
        conn.execute(
            "DELETE FROM contacts WHERE tenant_id = ? AND id = ?",
            (tenant_id, contact_id),
        )


# ---------------------------------------------------------------------------
# Deals
# ---------------------------------------------------------------------------

DEAL_STAGES = ["new", "qualified", "proposal", "negotiation", "won", "lost"]


def create_deal(tenant_id: int, title: str, value: float = 0.0,
                stage: str = "new", probability: int = 10,
                expected_close: str = "", contact_id: int | None = None,
                company_id: int | None = None) -> int:
    with transaction() as conn:
        cur = conn.execute(
            """INSERT INTO deals
               (tenant_id, contact_id, company_id, title, value, stage, probability, expected_close, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tenant_id, contact_id, company_id, title, value, stage, probability,
             expected_close, auth.iso(auth.utcnow())),
        )
        return cur.lastrowid


def list_deals(tenant_id: int, stage: str = "") -> list[sqlite3.Row]:
    if stage:
        return _rows(
            """SELECT d.*, co.name AS company_name
               FROM deals d LEFT JOIN companies co ON co.id = d.company_id
               WHERE d.tenant_id = ? AND d.stage = ? ORDER BY d.created_at DESC""",
            (tenant_id, stage),
        )
    return _rows(
        """SELECT d.*, co.name AS company_name
           FROM deals d LEFT JOIN companies co ON co.id = d.company_id
           WHERE d.tenant_id = ? ORDER BY d.created_at DESC""",
        (tenant_id,),
    )


def get_deal(tenant_id: int, deal_id: int) -> sqlite3.Row | None:
    return _one(
        "SELECT * FROM deals WHERE tenant_id = ? AND id = ?", (tenant_id, deal_id)
    )


def update_deal_stage(tenant_id: int, deal_id: int, stage: str) -> None:
    probability = {"new": 10, "qualified": 30, "proposal": 50,
                   "negotiation": 70, "won": 100, "lost": 0}.get(stage, 10)
    with transaction() as conn:
        conn.execute(
            "UPDATE deals SET stage = ?, probability = ? WHERE tenant_id = ? AND id = ?",
            (stage, probability, tenant_id, deal_id),
        )


def delete_deal(tenant_id: int, deal_id: int) -> None:
    with transaction() as conn:
        conn.execute(
            "DELETE FROM deals WHERE tenant_id = ? AND id = ?", (tenant_id, deal_id)
        )


def pipeline_summary(tenant_id: int) -> dict[str, Any]:
    rows = _rows(
        """SELECT stage, COUNT(*) AS count, COALESCE(SUM(value), 0) AS total
           FROM deals WHERE tenant_id = ? GROUP BY stage""",
        (tenant_id,),
    )
    summary = {stage: {"count": 0, "total": 0.0} for stage in DEAL_STAGES}
    for row in rows:
        summary[row["stage"]] = {"count": row["count"], "total": row["total"]}
    return summary


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

def create_task(tenant_id: int, title: str, due_date: str = "",
                priority: str = "medium", related_type: str = "",
                related_id: int | None = None) -> int:
    with transaction() as conn:
        cur = conn.execute(
            """INSERT INTO tasks
               (tenant_id, title, due_date, status, priority, related_type, related_id, created_at)
               VALUES (?, ?, ?, 'open', ?, ?, ?, ?)""",
            (tenant_id, title, due_date, priority, related_type, related_id,
             auth.iso(auth.utcnow())),
        )
        return cur.lastrowid


def list_tasks(tenant_id: int, status: str = "") -> list[sqlite3.Row]:
    if status:
        return _rows(
            "SELECT * FROM tasks WHERE tenant_id = ? AND status = ? ORDER BY due_date",
            (tenant_id, status),
        )
    return _rows(
        "SELECT * FROM tasks WHERE tenant_id = ? ORDER BY status, due_date",
        (tenant_id,),
    )


def toggle_task(tenant_id: int, task_id: int) -> None:
    with transaction() as conn:
        conn.execute(
            """UPDATE tasks SET status = CASE WHEN status = 'open' THEN 'done' ELSE 'open' END
               WHERE tenant_id = ? AND id = ?""",
            (tenant_id, task_id),
        )


def delete_task(tenant_id: int, task_id: int) -> None:
    with transaction() as conn:
        conn.execute(
            "DELETE FROM tasks WHERE tenant_id = ? AND id = ?", (tenant_id, task_id)
        )


# ---------------------------------------------------------------------------
# Activities (audit log)
# ---------------------------------------------------------------------------

def log_activity(tenant_id: int, user_id: int | None, action: str,
                 entity_type: str = "", entity_id: int | None = None,
                 detail: str = "") -> None:
    with transaction() as conn:
        conn.execute(
            """INSERT INTO activities
               (tenant_id, user_id, action, entity_type, entity_id, detail, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (tenant_id, user_id, action, entity_type, entity_id, detail,
             auth.iso(auth.utcnow())),
        )


def list_activities(tenant_id: int, limit: int = 20) -> list[sqlite3.Row]:
    return _rows(
        """SELECT a.*, u.full_name AS user_name
           FROM activities a LEFT JOIN users u ON u.id = a.user_id
           WHERE a.tenant_id = ? ORDER BY a.id DESC LIMIT ?""",
        (tenant_id, limit),
    )


# ---------------------------------------------------------------------------
# Dashboard metrics
# ---------------------------------------------------------------------------

def dashboard_metrics(tenant_id: int) -> dict[str, Any]:
    contacts = _one(
        "SELECT COUNT(*) AS n FROM contacts WHERE tenant_id = ?", (tenant_id,)
    )["n"]
    companies = _one(
        "SELECT COUNT(*) AS n FROM companies WHERE tenant_id = ?", (tenant_id,)
    )["n"]
    open_tasks = _one(
        "SELECT COUNT(*) AS n FROM tasks WHERE tenant_id = ? AND status = 'open'",
        (tenant_id,),
    )["n"]
    pipeline = _one(
        """SELECT COALESCE(SUM(value), 0) AS total FROM deals
           WHERE tenant_id = ? AND stage NOT IN ('won', 'lost')""",
        (tenant_id,),
    )["total"]
    won = _one(
        """SELECT COALESCE(SUM(value), 0) AS total FROM deals
           WHERE tenant_id = ? AND stage = 'won'""",
        (tenant_id,),
    )["total"]
    return {
        "contacts": contacts,
        "companies": companies,
        "open_tasks": open_tasks,
        "pipeline_value": pipeline,
        "won_value": won,
    }
