"""Database layer for the SaaS CRM.

Uses only the Python standard library (sqlite3). Provides connection
management, schema creation and small helpers used across the app.
"""
from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

# Default database location (can be overridden with the CRM_DB env var).
DEFAULT_DB_PATH = os.environ.get(
    "CRM_DB",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "crm.db"),
)

_local = threading.local()

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS tenants (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    slug        TEXT    NOT NULL UNIQUE,
    plan        TEXT    NOT NULL DEFAULT 'free',
    created_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id     INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email         TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    full_name     TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'member',
    created_at    TEXT    NOT NULL,
    UNIQUE (tenant_id, email)
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT    PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tenant_id  INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    created_at TEXT    NOT NULL,
    expires_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS companies (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id  INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name       TEXT    NOT NULL,
    domain     TEXT,
    industry   TEXT,
    created_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id  INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    company_id INTEGER REFERENCES companies(id) ON DELETE SET NULL,
    first_name TEXT    NOT NULL,
    last_name  TEXT,
    email      TEXT,
    phone      TEXT,
    title      TEXT,
    status     TEXT    NOT NULL DEFAULT 'lead',
    created_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS deals (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id      INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    contact_id     INTEGER REFERENCES contacts(id) ON DELETE SET NULL,
    company_id     INTEGER REFERENCES companies(id) ON DELETE SET NULL,
    title          TEXT    NOT NULL,
    value          REAL    NOT NULL DEFAULT 0,
    stage          TEXT    NOT NULL DEFAULT 'new',
    probability    INTEGER NOT NULL DEFAULT 10,
    expected_close TEXT,
    created_at     TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id    INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    title        TEXT    NOT NULL,
    due_date     TEXT,
    status       TEXT    NOT NULL DEFAULT 'open',
    priority     TEXT    NOT NULL DEFAULT 'medium',
    related_type TEXT,
    related_id   INTEGER,
    created_at   TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS activities (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tenant_id   INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action      TEXT    NOT NULL,
    entity_type TEXT,
    entity_id   INTEGER,
    detail      TEXT,
    created_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_contacts_tenant  ON contacts(tenant_id);
CREATE INDEX IF NOT EXISTS idx_companies_tenant ON companies(tenant_id);
CREATE INDEX IF NOT EXISTS idx_deals_tenant     ON deals(tenant_id);
CREATE INDEX IF NOT EXISTS idx_tasks_tenant     ON tasks(tenant_id);
CREATE INDEX IF NOT EXISTS idx_activities_tenant ON activities(tenant_id);
CREATE INDEX IF NOT EXISTS idx_sessions_user    ON sessions(user_id);
"""


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Return a thread-local connection to the database."""
    path = db_path or DEFAULT_DB_PATH
    key = f"conn::{path}"
    conn = getattr(_local, key, None)
    if conn is None:
        conn = _connect(path)
        setattr(_local, key, conn)
    return conn


@contextmanager
def transaction(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success and rolls back on error."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db(db_path: str | None = None) -> None:
    """Create the schema if it does not already exist."""
    conn = get_connection(db_path)
    conn.executescript(SCHEMA)
    conn.commit()


def reset_db(db_path: str | None = None) -> None:
    """Drop all tables and recreate the schema (used by tests)."""
    conn = get_connection(db_path)
    tables = [
        "activities", "tasks", "deals", "contacts",
        "companies", "sessions", "users", "tenants",
    ]
    for table in tables:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.commit()
    init_db(db_path)
