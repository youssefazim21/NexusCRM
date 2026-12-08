# NexusCRM — Multi-Tenant SaaS CRM

A complete, production-shaped **SaaS CRM** built entirely with the **Python
standard library** — no third-party dependencies, no build step, no `pip
install`. Just run it.

> Built with the App Builder tool. `app_type: saas`

---

## ✨ Features

| Area | What's included |
|------|-----------------|
| **Multi-tenancy** | Every record is scoped to a `tenant_id`. Data from one workspace can never leak into another (verified by tests). |
| **Auth** | Signup / login / logout, PBKDF2-HMAC-SHA256 password hashing with per-user salt, secure session tokens, HTTP-only cookies. |
| **CRM core** | Contacts, Companies, Deals (with a 6-stage pipeline), Tasks, and an Activity audit log. |
| **Dashboard** | Live metrics: contacts, companies, open tasks, open pipeline value, closed-won value, pipeline-by-stage table, recent activity. |
| **JSON API** | `/api/health` and `/api/summary` for integrations. |
| **UI** | Server-rendered HTML with a clean, responsive CSS design (no JS framework). |
| **Tests** | 15 unit + end-to-end HTTP tests via `unittest`. |

---

## 🚀 Quick start

```bash
# 1. (optional) load demo data — two workspaces with sample records
python3 -m saas_crm.seed

# 2. start the server
python3 -m saas_crm.app
```

Then open **http://localhost:8000** in your browser.

### Demo logins (after seeding)

| Workspace slug | Email | Password |
|----------------|-------|----------|
| `acme` | `jane@acme.com` | `password123` |
| `beta` | `john@beta.com` | `password123` |

Or click **Create one** on the login page to spin up your own workspace.

---

## 🧪 Running the tests

```bash
python3 -m unittest discover -s tests -v
```

Expected: **15 tests, all passing.**

---

## 📁 Project structure

```
CRM/
├── saas_crm/
│   ├── __init__.py       # package metadata
│   ├── db.py             # SQLite connection + schema (multi-tenant tables)
│   ├── auth.py           # password hashing + session tokens
│   ├── repository.py     # all data access, tenant-scoped
│   ├── views.py          # HTML rendering helpers
│   ├── app.py            # HTTP server, routing, handlers
│   ├── seed.py           # demo data loader
│   └── static/
│       └── style.css     # UI stylesheet
├── tests/
│   └── test_app.py       # unit + HTTP integration tests
└── README.md
```

---

## 🔌 API reference

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/health` | Liveness probe → `{"status": "ok"}` |
| `GET` | `/api/summary` | Tenant metrics + pipeline (requires session cookie) |

---

## ⚙️ Configuration

| Env var | Default | Purpose |
|---------|---------|---------|
| `PORT` | `8000` | HTTP port |
| `CRM_DB` | `./crm.db` | SQLite database file path |

---

## 🏗️ Architecture notes

- **Zero dependencies.** Uses `http.server`, `sqlite3`, `hashlib`, `hmac`,
  `secrets`, and `html` from the standard library only.
- **Tenant isolation** is enforced at the repository layer: every query
  includes `WHERE tenant_id = ?`.
- **Sessions** are opaque random tokens stored server-side with a 7-day
  expiry; the cookie is `HttpOnly` + `SameSite=Lax`.
- **Passwords** are never stored in plaintext — PBKDF2 with 120,000
  iterations and a 16-byte random salt.

---

## 📄 License

MIT — free to use, modify, and ship.
