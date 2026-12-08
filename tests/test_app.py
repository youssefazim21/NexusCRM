"""Tests for the SaaS CRM. Run with: python3 -m unittest discover -s tests"""
from __future__ import annotations

import os
import tempfile
import unittest

# Use a throwaway database for the test run.
_TMP = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TMP.close()
os.environ["CRM_DB"] = _TMP.name

from saas_crm import auth, repository as repo  # noqa: E402
from saas_crm.db import init_db, reset_db  # noqa: E402


class AuthTests(unittest.TestCase):
    def test_password_hash_roundtrip(self):
        stored = auth.hash_password("s3cret")
        self.assertTrue(auth.verify_password("s3cret", stored))
        self.assertFalse(auth.verify_password("wrong", stored))

    def test_hashes_are_salted(self):
        self.assertNotEqual(auth.hash_password("x"), auth.hash_password("x"))

    def test_token_is_unique(self):
        self.assertNotEqual(auth.new_token(), auth.new_token())


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        reset_db()
        init_db()
        self.tenant = repo.create_tenant("Test Co", "test", "pro")
        self.user = repo.create_user(self.tenant, "a@test.com", "pw123456", "Alice")

    def test_authenticate(self):
        self.assertIsNotNone(repo.authenticate(self.tenant, "a@test.com", "pw123456"))
        self.assertIsNone(repo.authenticate(self.tenant, "a@test.com", "nope"))

    def test_session_lifecycle(self):
        token = repo.create_session(self.user, self.tenant)
        self.assertIsNotNone(repo.get_session(token))
        repo.delete_session(token)
        self.assertIsNone(repo.get_session(token))

    def test_contact_crud(self):
        cid = repo.create_contact(self.tenant, "Bob", "Jones", "bob@test.com")
        self.assertEqual(len(repo.list_contacts(self.tenant)), 1)
        repo.update_contact(self.tenant, cid, status="customer")
        self.assertEqual(repo.get_contact(self.tenant, cid)["status"], "customer")
        repo.delete_contact(self.tenant, cid)
        self.assertEqual(len(repo.list_contacts(self.tenant)), 0)

    def test_deal_stage_updates_probability(self):
        did = repo.create_deal(self.tenant, "Big deal", 1000)
        repo.update_deal_stage(self.tenant, did, "won")
        self.assertEqual(repo.get_deal(self.tenant, did)["probability"], 100)

    def test_pipeline_summary(self):
        repo.create_deal(self.tenant, "A", 100, "new")
        repo.create_deal(self.tenant, "B", 200, "won")
        summary = repo.pipeline_summary(self.tenant)
        self.assertEqual(summary["new"]["count"], 1)
        self.assertEqual(summary["won"]["total"], 200)

    def test_task_toggle(self):
        tid = repo.create_task(self.tenant, "Do it")
        repo.toggle_task(self.tenant, tid)
        self.assertEqual(repo.list_tasks(self.tenant, "done")[0]["id"], tid)

    def test_tenant_isolation(self):
        other = repo.create_tenant("Other", "other", "free")
        repo.create_contact(self.tenant, "Mine")
        repo.create_contact(other, "Theirs")
        self.assertEqual(len(repo.list_contacts(self.tenant)), 1)
        self.assertEqual(repo.list_contacts(self.tenant)[0]["first_name"], "Mine")

    def test_dashboard_metrics(self):
        repo.create_contact(self.tenant, "X")
        repo.create_deal(self.tenant, "Open", 500, "proposal")
        repo.create_deal(self.tenant, "Closed", 300, "won")
        m = repo.dashboard_metrics(self.tenant)
        self.assertEqual(m["contacts"], 1)
        self.assertEqual(m["pipeline_value"], 500)
        self.assertEqual(m["won_value"], 300)


class HttpTests(unittest.TestCase):
    """End-to-end tests against a live server on a random port."""

    @classmethod
    def setUpClass(cls):
        reset_db()
        from saas_crm.app import create_server
        import threading
        cls.server = create_server(host="127.0.0.1", port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        # Seed a tenant for login tests.
        cls.tenant = repo.create_tenant("HTTP Co", "httpco", "pro")
        repo.create_user(cls.tenant, "u@httpco.com", "pw123456", "User")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def _opener(self):
        import urllib.request

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        return urllib.request.build_opener(NoRedirect)

    def _get(self, path, cookie=None):
        import urllib.request
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        if cookie:
            req.add_header("Cookie", cookie)
        try:
            with self._opener().open(req) as resp:
                return resp.status, resp.read().decode(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def _post(self, path, data, cookie=None):
        import urllib.request
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data.encode(), method="POST",
        )
        if cookie:
            req.add_header("Cookie", cookie)
        try:
            with self._opener().open(req) as resp:
                return resp.status, resp.read().decode(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def test_health(self):
        status, body, _ = self._get("/api/health")
        self.assertEqual(status, 200)
        self.assertIn("ok", body)

    def test_login_page(self):
        status, body, _ = self._get("/login")
        self.assertEqual(status, 200)
        self.assertIn("Sign in", body)

    def test_dashboard_requires_auth(self):
        status, _, headers = self._get("/dashboard")
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/login")

    def test_full_login_flow(self):
        status, _, headers = self._post(
            "/login", "slug=httpco&email=u@httpco.com&password=pw123456"
        )
        self.assertEqual(status, 303)
        self.assertEqual(headers.get("Location"), "/dashboard")
        set_cookie = headers.get("Set-Cookie", "")
        self.assertIn("session=", set_cookie)
        cookie = set_cookie.split(";")[0]
        status, body, _ = self._get("/dashboard", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertIn("Dashboard", body)
        self.assertIn("HTTP Co", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
