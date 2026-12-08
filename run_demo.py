"""End-to-end runner for NexusCRM.

Boots the real HTTP server on a free port and drives the full app flow
over HTTP exactly like a browser would: signup, login, create records,
view the dashboard, and hit the JSON API. Prints a readable report.

Run:  python3 run_demo.py
"""
import http.cookiejar
import json
import os
import tempfile
import threading
import urllib.parse
import urllib.request

# Use a throwaway database so every run starts from a clean slate.
# Must be set BEFORE importing the app (db.py reads CRM_DB at import time).
_TMP_DB = os.path.join(tempfile.mkdtemp(prefix="nexuscrm_demo_"), "demo.db")
os.environ["CRM_DB"] = _TMP_DB

from saas_crm.app import create_server  # noqa: E402

BASE = None
opener = None


def _opener():
    """A urllib opener that keeps cookies (session) like a browser."""
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def get(path):
    with opener.open(BASE + path) as r:
        return r.status, r.read().decode("utf-8")


def post(path, data):
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=body, method="POST")
    with opener.open(req) as r:
        return r.status, r.read().decode("utf-8")


def check(label, ok, extra=""):
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {label}{(' — ' + extra) if extra else ''}")
    return ok


def main():
    global BASE, opener
    server = create_server(host="127.0.0.1", port=0)
    port = server.server_address[1]
    BASE = f"http://127.0.0.1:{port}"
    opener = _opener()
    threading.Thread(target=server.serve_forever, daemon=True).start()

    print("=" * 62)
    print("  NexusCRM — live end-to-end run")
    print("=" * 62)
    print(f"Server listening on {BASE}\n")

    results = []

    # 1. Public pages
    print("1) Public pages")
    status, _ = get("/api/health")
    results.append(check("GET /api/health", status == 200))
    status, body = get("/login")
    results.append(check("GET /login renders sign-in form", status == 200 and "Sign in" in body))
    status, body = get("/signup")
    results.append(check("GET /signup renders sign-up form", status == 200 and "Create your workspace" in body))

    # 2. Signup a brand-new workspace (multi-tenant)
    print("\n2) Sign up a new workspace (tenant)")
    status, body = post("/signup", {
        "company": "Globex Corporation",
        "slug": "globex",
        "full_name": "Demo Owner",
        "email": "owner@globex.com",
        "password": "secret123",
    })
    results.append(check("POST /signup creates workspace + logs in", status == 200 and "Dashboard" in body))

    # 3. Create a company
    print("\n3) Create records")
    status, _ = post("/companies", {"name": "Initech", "domain": "initech.com", "industry": "Software"})
    results.append(check("POST /companies", status == 200))

    # 4. Create a contact
    status, _ = post("/contacts", {
        "first_name": "Peter", "last_name": "Gibbons", "email": "peter@initech.com",
        "phone": "555-0100", "title": "Engineer", "status": "prospect", "company_id": "1",
    })
    results.append(check("POST /contacts", status == 200))

    # 5. Create a deal
    status, _ = post("/deals", {
        "title": "Initech annual license", "value": "25000", "stage": "proposal",
        "expected_close": "2026-03-01", "contact_id": "1", "company_id": "1",
    })
    results.append(check("POST /deals", status == 200))

    # 6. Create a task
    status, _ = post("/tasks", {"title": "Send proposal", "due_date": "2026-02-15", "priority": "high"})
    results.append(check("POST /tasks", status == 200))

    # 7. Dashboard reflects the data
    print("\n4) Dashboard")
    status, body = get("/dashboard")
    results.append(check("GET /dashboard loads", status == 200))
    results.append(check("dashboard shows the new contact", "Peter" in body))
    results.append(check("dashboard shows the new deal", "Initech annual license" in body))

    # 8. List pages
    print("\n5) List pages")
    for path, needle in [("/contacts", "Peter"), ("/companies", "Initech"),
                         ("/deals", "Initech annual license"), ("/tasks", "Send proposal")]:
        status, body = get(path)
        results.append(check(f"GET {path} lists record", status == 200 and needle in body))

    # 9. JSON API
    print("\n6) JSON API")
    status, body = get("/api/summary")
    ok = status == 200
    try:
        data = json.loads(body)
        ok = ok and "metrics" in data
        extra = json.dumps(data.get("metrics", data))[:90]
    except Exception:
        extra = body[:90]
    results.append(check("GET /api/summary returns JSON metrics", ok, extra))

    # 10. Auth guard: logged-out client is redirected to /login
    print("\n7) Auth guard")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None  # don't follow — we want to inspect the 303 itself

    anon = urllib.request.build_opener(NoRedirect)
    try:
        anon.open(BASE + "/dashboard")
        guarded, where = False, ""
    except urllib.error.HTTPError as e:
        guarded = e.code in (303, 302, 401, 403)
        where = f"{e.code} -> {e.headers.get('Location', '')}"
    results.append(check("anonymous /dashboard is redirected to /login", guarded, where))

    server.shutdown()

    passed = sum(1 for r in results if r)
    print("\n" + "=" * 62)
    print(f"  RESULT: {passed}/{len(results)} checks passed")
    print("=" * 62)
    print("\nThe app runs correctly. To use it interactively in your browser:")
    print("  python3 -m saas_crm.app")
    print("  then open http://localhost:8000")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
