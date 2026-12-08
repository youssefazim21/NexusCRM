"""NexusCRM — a multi-tenant SaaS CRM built on the Python standard library.

Run with:  python3 -m saas_crm.app
Then open: http://localhost:8000
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from . import repository as repo
from . import views
from .db import init_db

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

# ---------------------------------------------------------------------------
# Routing table: (method, compiled-regex) -> handler name
# ---------------------------------------------------------------------------
ROUTES: list[tuple[str, re.Pattern, str]] = []


def route(method: str, pattern: str):
    compiled = re.compile(f"^{pattern}$")

    def decorator(func: Callable):
        ROUTES.append((method.upper(), compiled, func.__name__))
        return func

    return decorator


class Request:
    """Parsed HTTP request passed to handlers."""

    def __init__(self, method: str, path: str, query: dict, form: dict,
                 cookies: dict, match: re.Match | None):
        self.method = method
        self.path = path
        self.query = query
        self.form = form
        self.cookies = cookies
        self.match = match

    def param(self, name: str) -> str:
        return self.match.group(name) if self.match else ""

    def get(self, name: str, default: str = "") -> str:
        return self.form.get(name, self.query.get(name, default))

    def int_param(self, name: str) -> int:
        try:
            return int(self.param(name))
        except (TypeError, ValueError):
            return 0


class Response:
    def __init__(self, body: str = "", status: int = 200,
                 content_type: str = "text/html; charset=utf-8",
                 headers: dict | None = None):
        self.body = body
        self.status = status
        self.content_type = content_type
        self.headers = headers or {}


def redirect(location: str, *, flash: str = "") -> Response:
    headers = {"Location": location}
    if flash:
        headers["Set-Cookie"] = f"flash={urllib.parse.quote(flash)}; Path=/; Max-Age=10"
    return Response("", status=303, headers=headers)


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def current_user(req: Request):
    token = req.cookies.get("session")
    if not token:
        return None, None
    session = repo.get_session(token)
    if not session:
        return None, None
    user = repo.get_user(session["user_id"])
    tenant = repo.get_tenant(session["tenant_id"])
    return user, tenant


def require_auth(req: Request):
    user, tenant = current_user(req)
    if not user:
        return None, None, redirect("/login")
    return user, tenant, None


# ---------------------------------------------------------------------------
# Public routes
# ---------------------------------------------------------------------------

@route("GET", r"/")
def index(req: Request) -> Response:
    user, _ = current_user(req)
    if user:
        return redirect("/dashboard")
    return redirect("/login")


@route("GET", r"/login")
def login_page(req: Request) -> Response:
    body = views.flash(req.query.get("msg", ""), req.query.get("kind", "info"))
    body += """
    <h1>Sign in</h1>
    <p class="muted">Welcome back. Enter your workspace and credentials.</p>
    <form method="post" action="/login" class="stack">
      <label>Workspace slug<input name="slug" placeholder="acme" required></label>
      <label>Email<input type="email" name="email" placeholder="you@acme.com" required></label>
      <label>Password<input type="password" name="password" required></label>
      <button class="btn primary" type="submit">Sign in</button>
    </form>
    <p class="muted center">No workspace yet? <a href="/signup">Create one</a></p>
    """
    return Response(views.auth_layout("Sign in", body))


@route("POST", r"/login")
def login_submit(req: Request) -> Response:
    slug = req.get("slug").strip().lower()
    email = req.get("email").strip()
    password = req.get("password")
    tenant = repo.get_tenant_by_slug(slug)
    if not tenant:
        return redirect("/login?msg=Unknown+workspace&kind=error")
    user = repo.authenticate(tenant["id"], email, password)
    if not user:
        return redirect("/login?msg=Invalid+credentials&kind=error")
    token = repo.create_session(user["id"], tenant["id"])
    repo.log_activity(tenant["id"], user["id"], "signed in")
    resp = redirect("/dashboard")
    resp.headers["Set-Cookie"] = (
        f"session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800"
    )
    return resp


@route("GET", r"/signup")
def signup_page(req: Request) -> Response:
    body = views.flash(req.query.get("msg", ""), req.query.get("kind", "info"))
    body += """
    <h1>Create your workspace</h1>
    <p class="muted">Start your 14-day free trial. No credit card required.</p>
    <form method="post" action="/signup" class="stack">
      <label>Company name<input name="company" placeholder="Acme Inc." required></label>
      <label>Workspace slug<input name="slug" placeholder="acme" pattern="[a-z0-9-]+" required></label>
      <label>Your name<input name="full_name" placeholder="Jane Doe" required></label>
      <label>Email<input type="email" name="email" placeholder="you@acme.com" required></label>
      <label>Password<input type="password" name="password" minlength="6" required></label>
      <button class="btn primary" type="submit">Create workspace</button>
    </form>
    <p class="muted center">Already have an account? <a href="/login">Sign in</a></p>
    """
    return Response(views.auth_layout("Sign up", body))


@route("POST", r"/signup")
def signup_submit(req: Request) -> Response:
    company = req.get("company").strip()
    slug = req.get("slug").strip().lower()
    full_name = req.get("full_name").strip()
    email = req.get("email").strip()
    password = req.get("password")
    if not all([company, slug, full_name, email, password]):
        return redirect("/signup?msg=All+fields+are+required&kind=error")
    if repo.get_tenant_by_slug(slug):
        return redirect("/signup?msg=Workspace+slug+already+taken&kind=error")
    tenant_id = repo.create_tenant(company, slug, plan="trial")
    user_id = repo.create_user(tenant_id, email, password, full_name, role="owner")
    repo.log_activity(tenant_id, user_id, "created workspace", detail=company)
    token = repo.create_session(user_id, tenant_id)
    resp = redirect("/dashboard")
    resp.headers["Set-Cookie"] = (
        f"session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800"
    )
    return resp


@route("GET", r"/logout")
def logout(req: Request) -> Response:
    token = req.cookies.get("session")
    if token:
        repo.delete_session(token)
    resp = redirect("/login?msg=Signed+out&kind=info")
    resp.headers["Set-Cookie"] = "session=; Path=/; Max-Age=0"
    return resp


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@route("GET", r"/dashboard")
def dashboard(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    m = repo.dashboard_metrics(tenant["id"])
    pipeline = repo.pipeline_summary(tenant["id"])
    activities = repo.list_activities(tenant["id"], limit=8)
    tasks = repo.list_tasks(tenant["id"], status="open")[:5]

    stats = (
        '<div class="stats">'
        + views.stat_card("Contacts", str(m["contacts"]))
        + views.stat_card("Companies", str(m["companies"]))
        + views.stat_card("Open tasks", str(m["open_tasks"]))
        + views.stat_card("Pipeline", views.money(m["pipeline_value"]), "open deals")
        + views.stat_card("Won", views.money(m["won_value"]), "closed won")
        + "</div>"
    )

    stage_rows = []
    for stage in views.STAGES:
        data = pipeline[stage]
        stage_rows.append([
            views.badge(views.STAGE_LABELS[stage], stage),
            str(data["count"]),
            views.money(data["total"]),
        ])
    pipeline_table = views.table(["Stage", "Deals", "Value"], stage_rows)

    task_rows = [
        [views.esc(t["title"]), views.esc(t["due_date"] or "—"),
         views.badge(t["priority"], t["priority"])]
        for t in tasks
    ]
    task_table = views.table(["Task", "Due", "Priority"], task_rows,
                             empty="No open tasks. Nice!")

    activity_rows = [
        [views.esc(a["user_name"] or "System"), views.esc(a["action"]),
         views.esc(a["detail"] or ""), views.esc(a["created_at"][:16].replace("T", " "))]
        for a in activities
    ]
    activity_table = views.table(["User", "Action", "Detail", "When"], activity_rows)

    body = f"""
    <div class="page-head">
      <div><h1>Dashboard</h1>
      <p class="muted">Welcome back, {views.esc(user['full_name'])}.</p></div>
      <a class="btn primary" href="/deals">View pipeline</a>
    </div>
    {stats}
    <div class="grid-2">
      <section class="card"><h2>Pipeline by stage</h2>{pipeline_table}</section>
      <section class="card"><h2>Open tasks</h2>{task_table}</section>
    </div>
    <section class="card"><h2>Recent activity</h2>{activity_table}</section>
    """
    return Response(views.layout("Dashboard", body, user=dict(user),
                                 tenant=dict(tenant), active="dashboard"))


# ---------------------------------------------------------------------------
# Contacts
# ---------------------------------------------------------------------------

@route("GET", r"/contacts")
def contacts_page(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    search = req.query.get("q", "")
    contacts = repo.list_contacts(tenant["id"], search)
    companies = repo.list_companies(tenant["id"])
    options = "".join(
        f'<option value="{c["id"]}">{views.esc(c["name"])}</option>' for c in companies
    )
    rows = [
        [views.esc(f"{c['first_name']} {c['last_name'] or ''}".strip()),
         views.esc(c["email"] or "—"),
         views.esc(c["company_name"] or "—"),
         views.badge(c["status"], c["status"]),
         f'<a class="link" href="/contacts/{c["id"]}/delete">Delete</a>']
        for c in contacts
    ]
    body = f"""
    <div class="page-head"><h1>Contacts</h1>
      <form class="inline" method="get" action="/contacts">
        <input name="q" value="{views.esc(search)}" placeholder="Search contacts…">
        <button class="btn" type="submit">Search</button>
      </form>
    </div>
    <section class="card">
      <h2>Add contact</h2>
      <form method="post" action="/contacts" class="grid-form">
        <label>First name<input name="first_name" required></label>
        <label>Last name<input name="last_name"></label>
        <label>Email<input type="email" name="email"></label>
        <label>Phone<input name="phone"></label>
        <label>Title<input name="title"></label>
        <label>Status
          <select name="status">
            <option value="lead">Lead</option>
            <option value="prospect">Prospect</option>
            <option value="customer">Customer</option>
          </select></label>
        <label>Company<select name="company_id"><option value="">—</option>{options}</select></label>
        <button class="btn primary" type="submit">Add contact</button>
      </form>
    </section>
    <section class="card"><h2>All contacts ({len(contacts)})</h2>
      {views.table(["Name", "Email", "Company", "Status", ""], rows, empty="No contacts yet.")}
    </section>
    """
    return Response(views.layout("Contacts", body, user=dict(user),
                                 tenant=dict(tenant), active="contacts"))


@route("POST", r"/contacts")
def contacts_create(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    company_id = req.get("company_id")
    cid = repo.create_contact(
        tenant["id"], req.get("first_name").strip(), req.get("last_name").strip(),
        req.get("email").strip(), req.get("phone").strip(), req.get("title").strip(),
        req.get("status", "lead"), int(company_id) if company_id else None,
    )
    repo.log_activity(tenant["id"], user["id"], "created contact",
                      "contact", cid, req.get("first_name"))
    return redirect("/contacts")


@route("GET", r"/contacts/(?P<id>\d+)/delete")
def contacts_delete(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    repo.delete_contact(tenant["id"], req.int_param("id"))
    repo.log_activity(tenant["id"], user["id"], "deleted contact",
                      "contact", req.int_param("id"))
    return redirect("/contacts")


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------

@route("GET", r"/companies")
def companies_page(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    companies = repo.list_companies(tenant["id"])
    rows = [
        [views.esc(c["name"]), views.esc(c["domain"] or "—"),
         views.esc(c["industry"] or "—"),
         f'<a class="link" href="/companies/{c["id"]}/delete">Delete</a>']
        for c in companies
    ]
    body = f"""
    <div class="page-head"><h1>Companies</h1></div>
    <section class="card">
      <h2>Add company</h2>
      <form method="post" action="/companies" class="grid-form">
        <label>Name<input name="name" required></label>
        <label>Domain<input name="domain" placeholder="acme.com"></label>
        <label>Industry<input name="industry"></label>
        <button class="btn primary" type="submit">Add company</button>
      </form>
    </section>
    <section class="card"><h2>All companies ({len(companies)})</h2>
      {views.table(["Name", "Domain", "Industry", ""], rows, empty="No companies yet.")}
    </section>
    """
    return Response(views.layout("Companies", body, user=dict(user),
                                 tenant=dict(tenant), active="companies"))


@route("POST", r"/companies")
def companies_create(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    cid = repo.create_company(tenant["id"], req.get("name").strip(),
                              req.get("domain").strip(), req.get("industry").strip())
    repo.log_activity(tenant["id"], user["id"], "created company",
                      "company", cid, req.get("name"))
    return redirect("/companies")


@route("GET", r"/companies/(?P<id>\d+)/delete")
def companies_delete(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    repo.delete_company(tenant["id"], req.int_param("id"))
    repo.log_activity(tenant["id"], user["id"], "deleted company",
                      "company", req.int_param("id"))
    return redirect("/companies")


# ---------------------------------------------------------------------------
# Deals
# ---------------------------------------------------------------------------

@route("GET", r"/deals")
def deals_page(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    stage = req.query.get("stage", "")
    deals = repo.list_deals(tenant["id"], stage)
    contacts = repo.list_contacts(tenant["id"])
    companies = repo.list_companies(tenant["id"])
    contact_opts = "".join(
        f'<option value="{c["id"]}">{views.esc(c["first_name"])} {views.esc(c["last_name"] or "")}</option>'
        for c in contacts
    )
    company_opts = "".join(
        f'<option value="{c["id"]}">{views.esc(c["name"])}</option>' for c in companies
    )
    stage_opts = "".join(
        f'<option value="{s}">{views.STAGE_LABELS[s]}</option>' for s in views.STAGES
    )
    rows = [
        [views.esc(d["title"]), views.esc(d["company_name"] or "—"),
         views.money(d["value"]), views.badge(views.STAGE_LABELS.get(d["stage"], d["stage"]), d["stage"]),
         f'{d["probability"]}%',
         f'<a class="link" href="/deals/{d["id"]}/delete">Delete</a>']
        for d in deals
    ]
    filter_links = " ".join(
        f'<a class="chip{" active" if s == stage else ""}" href="/deals?stage={s}">'
        f'{views.STAGE_LABELS[s]}</a>' for s in views.STAGES
    )
    body = f"""
    <div class="page-head"><h1>Deals</h1></div>
    <section class="card">
      <h2>Add deal</h2>
      <form method="post" action="/deals" class="grid-form">
        <label>Title<input name="title" required></label>
        <label>Value<input type="number" name="value" step="100" value="0"></label>
        <label>Stage<select name="stage">{stage_opts}</select></label>
        <label>Expected close<input type="date" name="expected_close"></label>
        <label>Contact<select name="contact_id"><option value="">—</option>{contact_opts}</select></label>
        <label>Company<select name="company_id"><option value="">—</option>{company_opts}</select></label>
        <button class="btn primary" type="submit">Add deal</button>
      </form>
    </section>
    <section class="card">
      <div class="chips"><a class="chip{" active" if not stage else ""}" href="/deals">All</a>{filter_links}</div>
      <h2>Deals ({len(deals)})</h2>
      {views.table(["Title", "Company", "Value", "Stage", "Prob.", ""], rows, empty="No deals yet.")}
    </section>
    """
    return Response(views.layout("Deals", body, user=dict(user),
                                 tenant=dict(tenant), active="deals"))


@route("POST", r"/deals")
def deals_create(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    try:
        value = float(req.get("value") or 0)
    except ValueError:
        value = 0.0
    contact_id = req.get("contact_id")
    company_id = req.get("company_id")
    did = repo.create_deal(
        tenant["id"], req.get("title").strip(), value, req.get("stage", "new"),
        contact_id=int(contact_id) if contact_id else None,
        company_id=int(company_id) if company_id else None,
        expected_close=req.get("expected_close", ""),
    )
    repo.log_activity(tenant["id"], user["id"], "created deal",
                      "deal", did, req.get("title"))
    return redirect("/deals")


@route("GET", r"/deals/(?P<id>\d+)/delete")
def deals_delete(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    repo.delete_deal(tenant["id"], req.int_param("id"))
    repo.log_activity(tenant["id"], user["id"], "deleted deal",
                      "deal", req.int_param("id"))
    return redirect("/deals")


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

@route("GET", r"/tasks")
def tasks_page(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    tasks = repo.list_tasks(tenant["id"])
    rows = []
    for t in tasks:
        done = t["status"] == "done"
        title = f'<span class="{"done" if done else ""}">{views.esc(t["title"])}</span>'
        toggle = (f'<a class="link" href="/tasks/{t["id"]}/toggle">'
                  f'{"Reopen" if done else "Complete"}</a>')
        rows.append([title, views.esc(t["due_date"] or "—"),
                     views.badge(t["priority"], t["priority"]),
                     views.badge(t["status"], "won" if done else "new"),
                     toggle,
                     f'<a class="link" href="/tasks/{t["id"]}/delete">Delete</a>'])
    body = f"""
    <div class="page-head"><h1>Tasks</h1></div>
    <section class="card">
      <h2>Add task</h2>
      <form method="post" action="/tasks" class="grid-form">
        <label>Title<input name="title" required></label>
        <label>Due date<input type="date" name="due_date"></label>
        <label>Priority<select name="priority">
          <option value="low">Low</option>
          <option value="medium" selected>Medium</option>
          <option value="high">High</option></select></label>
        <button class="btn primary" type="submit">Add task</button>
      </form>
    </section>
    <section class="card"><h2>All tasks ({len(tasks)})</h2>
      {views.table(["Task", "Due", "Priority", "Status", "", ""], rows, empty="No tasks yet.")}
    </section>
    """
    return Response(views.layout("Tasks", body, user=dict(user),
                                 tenant=dict(tenant), active="tasks"))


@route("POST", r"/tasks")
def tasks_create(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    tid = repo.create_task(tenant["id"], req.get("title").strip(),
                           req.get("due_date", ""), req.get("priority", "medium"))
    repo.log_activity(tenant["id"], user["id"], "created task",
                      "task", tid, req.get("title"))
    return redirect("/tasks")


@route("GET", r"/tasks/(?P<id>\d+)/toggle")
def tasks_toggle(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    repo.toggle_task(tenant["id"], req.int_param("id"))
    return redirect("/tasks")


@route("GET", r"/tasks/(?P<id>\d+)/delete")
def tasks_delete(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    repo.delete_task(tenant["id"], req.int_param("id"))
    return redirect("/tasks")


# ---------------------------------------------------------------------------
# Activity
# ---------------------------------------------------------------------------

@route("GET", r"/activity")
def activity_page(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return redir
    activities = repo.list_activities(tenant["id"], limit=100)
    rows = [
        [views.esc(a["created_at"][:19].replace("T", " ")),
         views.esc(a["user_name"] or "System"), views.esc(a["action"]),
         views.esc(a["entity_type"] or "—"), views.esc(a["detail"] or "")]
        for a in activities
    ]
    body = f"""
    <div class="page-head"><h1>Activity log</h1></div>
    <section class="card">
      {views.table(["When", "User", "Action", "Entity", "Detail"], rows, empty="No activity yet.")}
    </section>
    """
    return Response(views.layout("Activity", body, user=dict(user),
                                 tenant=dict(tenant), active="activity"))


# ---------------------------------------------------------------------------
# JSON API (for programmatic access / integrations)
# ---------------------------------------------------------------------------

@route("GET", r"/api/health")
def api_health(req: Request) -> Response:
    return Response(json.dumps({"status": "ok", "service": "nexuscrm"}),
                    content_type="application/json")


@route("GET", r"/api/summary")
def api_summary(req: Request) -> Response:
    user, tenant, redir = require_auth(req)
    if redir:
        return Response(json.dumps({"error": "unauthorized"}), status=401,
                        content_type="application/json")
    payload = {
        "tenant": tenant["slug"],
        "metrics": repo.dashboard_metrics(tenant["id"]),
        "pipeline": repo.pipeline_summary(tenant["id"]),
    }
    return Response(json.dumps(payload, indent=2), content_type="application/json")


# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------

def serve_static(path: str) -> Response:
    rel = path[len("/static/"):]
    safe = os.path.normpath(rel).lstrip("/\\")
    full = os.path.join(STATIC_DIR, safe)
    if not full.startswith(STATIC_DIR) or not os.path.isfile(full):
        return Response("Not found", status=404)
    ctype = "text/css" if full.endswith(".css") else "application/octet-stream"
    if full.endswith(".js"):
        ctype = "application/javascript"
    with open(full, "r", encoding="utf-8") as fh:
        return Response(fh.read(), content_type=f"{ctype}; charset=utf-8")


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "NexusCRM/1.0"

    def log_message(self, fmt, *args):  # quieter logging
        pass

    def _parse_cookies(self) -> dict:
        jar = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return {k: m.value for k, m in jar.items()}

    def _read_form(self) -> dict:
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        parsed = urllib.parse.parse_qs(raw, keep_blank_values=True)
        return {k: v[0] for k, v in parsed.items()}

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = {k: v[0] for k, v in
                 urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items()}

        if path.startswith("/static/"):
            resp = serve_static(path)
            self._send(resp)
            return

        form = self._read_form() if method == "POST" else {}
        req = Request(method, path, query, form, self._parse_cookies(), None)

        for route_method, pattern, handler_name in ROUTES:
            if route_method != method:
                continue
            match = pattern.match(path)
            if match:
                req.match = match
                handler = globals()[handler_name]
                resp = handler(req)
                self._send(resp)
                return

        self._send(Response("<h1>404 — Not found</h1>", status=404))

    def _send(self, resp: Response) -> None:
        payload = resp.body.encode("utf-8")
        self.send_response(resp.status)
        self.send_header("Content-Type", resp.content_type)
        self.send_header("Content-Length", str(len(payload)))
        for key, value in resp.headers.items():
            self.send_header(key, value)
        self.end_headers()
        if resp.status != 303:
            self.wfile.write(payload)

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")


def create_server(host: str = "0.0.0.0", port: int = 8000) -> ThreadingHTTPServer:
    init_db()
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    server = create_server(port=port)
    print(f"NexusCRM running at http://localhost:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    main()
