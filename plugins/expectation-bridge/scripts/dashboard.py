#!/usr/bin/env python3
"""A thread-bound, read-only localhost view of Expectation Bridge state."""

from __future__ import annotations

import argparse
import hmac
import json
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit


WEB_ROOT = Path(__file__).resolve().parent.parent / "web"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/demo.js": ("demo.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port: int, thread_id: str, token: str, state_provider: Callable[[], dict]):
        self.thread_id = thread_id
        self.access_token = token
        self.state_provider = state_provider
        super().__init__(("127.0.0.1", port), DashboardHandler)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/#token={self.access_token}"


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardServer
    server_version = "ExpectationBridge"
    sys_version = ""

    def log_message(self, _format: str, *args: object) -> None:
        # Requests can contain user-provided paths. Keep both logs and tokens quiet.
        return

    def _send(self, code: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; object-src 'none'")
        if code == 405:
            self.send_header("Allow", "GET")
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except ConnectionError:
            # Browsers cancel in-flight polls on navigation or timeout.
            self.close_connection = True

    def _error(self, code: int, message: str) -> None:
        self._send(code, json.dumps({"error": message}, ensure_ascii=False).encode("utf-8"))

    def _local_request(self) -> bool:
        hosts = self.headers.get_all("Host", [])
        allowed = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if len(hosts) != 1 or hosts[0].lower() not in allowed:
            self._error(403, "Local Host required")
            return False
        origin = self.headers.get("Origin")
        if origin is not None and origin.lower() != "http://" + hosts[0].lower():
            self._error(403, "Same-origin request required")
            return False
        if self.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
            self._error(403, "Cross-site request rejected")
            return False
        return True

    def do_GET(self) -> None:
        if not self._local_request():
            return
        try:
            target = urlsplit(self.path)
        except ValueError:
            self._error(400, "Invalid request path")
            return
        if target.scheme or target.netloc:
            self._error(400, "Origin-form request required")
            return
        if target.path == "/api/state":
            if target.query:
                self._error(400, "This view has one fixed task")
                return
            auth = self.headers.get_all("Authorization", [])
            expected = "Bearer " + self.server.access_token
            if len(auth) != 1 or not hmac.compare_digest(auth[0].encode("utf-8"), expected.encode("utf-8")):
                self._error(401, "Valid access token required")
                return
            try:
                payload = self.server.state_provider()
                # Never serve state from an accidentally misrouted provider.
                if payload.get("thread_id") != self.server.thread_id:
                    raise ValueError("Thread identity mismatch")
                body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            except Exception:
                self._error(503, "Task state is temporarily unavailable")
                return
            self._send(200, body)
            return
        asset = ASSETS.get(target.path)
        if asset is None:
            self._error(404, "Not found")
            return
        try:
            body = (WEB_ROOT / asset[0]).read_bytes()
        except OSError:
            self._error(503, "Dashboard assets are unavailable")
            return
        self._send(200, body, asset[1])

    def _reject_write(self) -> None:
        if self._local_request():
            self._error(405, "This dashboard is read-only")

    do_POST = _reject_write
    do_PUT = _reject_write
    do_PATCH = _reject_write
    do_DELETE = _reject_write
    do_OPTIONS = _reject_write
    do_HEAD = _reject_write


def create_server(data_dir: Path, thread_id: str, port: int = 0, *, token: str | None = None,
                  state_provider: Callable[[], dict] | None = None) -> DashboardServer:
    """Create without starting. The optional provider supports isolated HTTP tests."""
    if not thread_id or not thread_id.strip():
        raise ValueError("A fixed thread id is required")
    if not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535")
    if state_provider is None:
        from bridge_core import Store
        from projections import panel_view
        store = Store(Path(data_dir))
        def state_provider():
            state = store.read(thread_id)
            view = panel_view(state)
            # Learning queries are opt-in, and never expose other conversations.
            if state["enabled"] and state.get("learning", {}).get("enabled"):
                import sqlite3
                from calibration import Calibration, MIN_COMPARISONS, MIN_SAMPLES
                try:
                    learning = (state.get("task") or {}).get("budget", {}).get("learning", {})
                    view["learning_summary"] = {
                        **Calibration(store.data_dir).summary(state["learning"], learning.get("id")),
                        "min_samples": MIN_SAMPLES, "min_comparisons": MIN_COMPARISONS,
                    }
                except (OSError, ValueError, sqlite3.Error):
                    view["learning_summary"] = {"mode": "unavailable"}
            return view
    return DashboardServer(port, thread_id, token or secrets.token_urlsafe(32), state_provider)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open a local, read-only Expectation Bridge dashboard.")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--thread")
    parser.add_argument("--demo", action="store_true", help="Browser-only examples; no plugin install or task state")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args(argv)
    if not args.demo and (args.data_dir is None or not args.thread):
        parser.error("Live view requires --data-dir and --thread; use --demo for examples")
    try:
        server = (DashboardServer(args.port, "browser-demo", secrets.token_urlsafe(32), lambda: {"thread_id": "browser-demo", "enabled": False})
                  if args.demo else create_server(args.data_dir, args.thread, args.port))
    except (OSError, ValueError, ImportError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_port}/?demo=1" if args.demo else server.url
    print(json.dumps({"url": url, "host": "127.0.0.1", "port": server.server_port}), flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
