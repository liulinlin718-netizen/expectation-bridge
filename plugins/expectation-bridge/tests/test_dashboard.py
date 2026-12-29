"""Verify the localhost security boundary and thread-bound read-only surface."""

from __future__ import annotations

import copy
import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from dashboard import create_server


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.reads = 0
        self.view = {
            "schema_version": 1, "enabled": True, "thread_id": "thread-a",
            "task": {"title": "仅属于 A 的任务", "status": "running"},
            "elapsed_seconds": 3, "remaining_range": {"min_seconds": 57, "max_seconds": 117},
            "completed_steps": 0, "total_steps": 1, "forecast_stale": False,
        }
        def state():
            self.reads += 1
            return copy.deepcopy(self.view)
        self.server = create_server(Path("unused-by-test-provider"), "thread-a", token="test-access-token", state_provider=state)
        self.worker = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.worker.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(timeout=2)

    def request(self, path="/api/state", method="GET", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def auth(self, **extra):
        return {"Authorization": "Bearer test-access-token", **extra}

    def test_authenticated_read_returns_only_fixed_thread(self):
        status, headers, body = self.request(headers=self.auth())
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["thread_id"], "thread-a")
        self.assertEqual(self.reads, 1)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_missing_or_wrong_token_does_not_read_state(self):
        for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic test-access-token"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.request(headers=headers)[0], 401)
        self.assertEqual(self.reads, 0)

    def test_query_cannot_select_another_thread_or_pass_token(self):
        for path in ("/api/state?thread=thread-b", "/api/state?token=test-access-token"):
            self.assertEqual(self.request(path, headers=self.auth())[0], 400)
        self.assertEqual(self.reads, 0)

    def test_nonlocal_host_and_cross_origin_are_rejected(self):
        for extra in (
            {"Host": "attacker.example"},
            {"Host": f"127.0.0.1.evil:{self.server.server_port}"},
            {"Host": "127.0.0.1:1"},
            {"Origin": "https://attacker.example"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            with self.subTest(headers=extra):
                self.assertEqual(self.request(headers=self.auth(**extra))[0], 403)
        self.assertEqual(self.reads, 0)

    def test_same_origin_browser_request_succeeds(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        status, _, _ = self.request(headers=self.auth(Origin=origin, **{"Sec-Fetch-Site": "same-origin"}))
        self.assertEqual(status, 200)

    def test_write_and_preflight_methods_are_unavailable(self):
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"):
            with self.subTest(method=method):
                status, headers, _ = self.request(method=method, headers=self.auth())
                self.assertEqual(status, 405)
                self.assertEqual(headers["Allow"], "GET")
        self.assertEqual(self.reads, 0)

    def test_static_assets_have_no_state_or_credentials(self):
        for path in ("/", "/?compact=1", "/?demo=1", "/app.js", "/demo.js", "/style.css"):
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertNotIn("仅属于 A 的任务".encode(), body)
                self.assertNotIn(b"test-access-token", body)
                self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(self.reads, 0)

    def test_no_file_traversal_directory_or_thread_listing(self):
        for path in ("/../scripts/dashboard.py", "/%2e%2e/scripts/dashboard.py", "/api/threads", "/web/", "/data/"):
            self.assertEqual(self.request(path, headers=self.auth())[0], 404)
        self.assertEqual(self.reads, 0)

    def test_bad_state_does_not_expose_exception_or_other_thread(self):
        self.view["thread_id"] = "thread-b"
        status, _, body = self.request(headers=self.auth())
        self.assertEqual(status, 503)
        self.assertNotIn(b"thread-b", body)
        self.assertNotIn("仅属于 A 的任务".encode(), body)

    def test_token_is_only_in_startup_url_fragment(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertIn("/#token=test-access-token", self.server.url)
        self.assertNotIn("?token", self.server.url)


class CoreDashboardIntegrationTests(unittest.TestCase):
    def test_real_store_updates_are_visible_without_restarting_the_server(self):
        from bridge_core import Store
        with tempfile.TemporaryDirectory(prefix="expectation-dashboard-") as directory:
            data_dir = Path(directory) / "state"
            store = Store(data_dir)
            server = create_server(data_dir, "http-thread", token="integration-token")
            worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
            worker.start()
            def get_state():
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    connection.request("GET", "/api/state", headers={"Authorization": "Bearer integration-token"})
                    response = connection.getresponse()
                    self.assertEqual(response.status, 200)
                    return json.loads(response.read())
                finally:
                    connection.close()
            try:
                self.assertFalse(get_state()["enabled"])
                self.assertFalse(data_dir.exists(), "Viewing an unknown thread must not create state")
                store.activate("http-thread")
                payload = {
                    "task_id": "http-task", "title": "真实记录的显示测试",
                    "expectation": {"outcome": "结果可见", "scope": "一个任务", "depth": "验证读取", "evidence": ["用户要求验证显示"], "unresolved": []},
                    "clarification": None,
                    "plan": [{"id": "verify", "label": "验证", "status": "in_progress"}],
                    "forecast": {"min_seconds": 60, "max_seconds": 120, "basis": "一次读取与验证"},
                    "reason": "首次估算",
                }
                store.record("http-thread", payload)
                first = get_state()
                self.assertEqual(first["task"]["title"], payload["title"])
                self.assertEqual(first["total_steps"], 1)
                self.assertNotIn("task_id", first["task"])
                self.assertNotIn("plan", first["task"]["revisions"][0])
                self.assertNotIn("expectation", first["task"]["revisions"][0])
                payload["plan"][0]["status"] = "completed"
                payload["reason"] = "验证已经通过"
                payload["expected_revision"] = 1
                store.record("http-thread", payload)
                store.finish("http-thread", {"task_id": "http-task", "expected_revision": 2, "evidence": ["HTTP 读取到当前任务"]})
                finished = get_state()
                self.assertEqual(finished["task"]["status"], "completed")
                self.assertEqual(finished["completed_steps"], 1)
                store.learning("http-thread", "thread")
                plan = store.start("http-thread", {"outcome": "Result", "scope": "One", "depth": "Verify",
                                   "minutes": [2, 4], "basis": "Known work", "model": "example"}, before_work=True)
                task = plan["task"]
                store.finish("http-thread", {"task_id": task["task_id"], "expected_revision": task["revision"],
                             "completed_steps": [], "evidence": ["Checked"], "timing_complete": False})
                summary = get_state()["learning_summary"]
                self.assertEqual(summary["current"]["status"], "excluded")
                self.assertIn("timing_unconfirmed", summary["current"]["reason"])
                self.assertNotIn(task["budget"]["learning"]["id"], json.dumps(summary))
                self.assertGreater(summary["min_samples"], 0)
                self.assertGreater(summary["min_comparisons"], 0)
                store.disable("http-thread")
                self.assertFalse(get_state()["enabled"])
                self.assertIsNone(get_state()["task"])
            finally:
                server.shutdown()
                server.server_close()
                worker.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
