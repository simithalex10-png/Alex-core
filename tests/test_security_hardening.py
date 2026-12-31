"""Regression tests for HTTP security headers, connector limits and private editor origin checks."""
import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

from argon2 import PasswordHasher

import alex_muse_mcp
import servidor


class SecurityHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)
        cls.host = "127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.env = patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": PasswordHasher().hash("hardening-admin-secret"),
            "ALEX_SESSION_SIGNING_KEY": "hardening-session-signing-key-0123456789",
            "ALEX_ACCESS_PASSWORD": "",
            "DATABASE_URL": "",
            "ALEX_MUSE_MCP_TOKEN": "mcp-hardening-secret",
            "ALEX_GPU_WORKER_TOKEN": "gpu-hardening-secret",
        }, clear=False)
        self.env.start()
        with servidor.CHAT_RATE_LOCK:
            servidor.CHAT_RATE_BUCKETS.clear()
        with servidor.LIVE_SESSION_RATE_LOCK:
            servidor.LIVE_SESSION_RATE_BUCKETS.clear()
        with servidor.WORKER_RATE_LOCK:
            servidor.WORKER_RATE_BUCKETS.clear()
        with servidor.AUTH_LOCK:
            servidor.AUTH_FAILURES.clear()

    def tearDown(self):
        self.env.stop()

    def open(self, path, method="GET", data=None, headers=None):
        request = urllib.request.Request(
            self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_json_and_html_responses_include_baseline_security_headers(self):
        status, headers, _ = self.open("/health")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("microphone=(self)", headers.get("Permissions-Policy", ""))
        self.assertNotIn("Strict-Transport-Security", headers)

        status, headers, body = self.open("/")
        self.assertEqual(status, 200)
        self.assertIn(b"ALEX CORE", body)
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertIn("frame-ancestors 'none'", headers.get("Content-Security-Policy", ""))

    def test_hsts_is_sent_only_when_forwarded_proto_is_https(self):
        status, headers, _ = self.open("/health", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Strict-Transport-Security"),
                         "max-age=31536000; includeSubDomains")

    def test_svg_assets_are_served_with_scriptless_csp(self):
        status, headers, body = self.open("/alex-avatar.svg")
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b"<svg"))
        policy = headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'none'", policy)
        self.assertIn("default-src 'none'", policy)

    def test_constant_time_secret_compare_rejects_length_mismatch(self):
        self.assertTrue(servidor.constant_time_secret_equals("same-secret", "same-secret"))
        self.assertFalse(servidor.constant_time_secret_equals("short", "much-longer-secret"))
        self.assertFalse(servidor.constant_time_secret_equals("same-secret", ""))

    def test_mcp_rejects_bearer_tokens_of_different_length(self):
        status, body = alex_muse_mcp.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "Bearer short")
        self.assertEqual(status, 401)
        self.assertEqual(body["error"]["code"], -32001)

    def live_session_headers(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        return {"Content-Type": "application/json", "X-Alex-Session": token}

    def test_live_session_rejects_unauthenticated_requests_without_provider_token(self):
        with patch("live_voice.create_live_session") as create_session:
            status, _, raw = self.open(
                "/api/live/session", method="POST",
                data=b'{"voice":"Aoede"}',
                headers={"Content-Type": "application/json"})
        body = json.loads(raw.decode("utf-8"))
        self.assertEqual(status, 401)
        self.assertNotIn("authToken", body)
        create_session.assert_not_called()

    def test_live_session_succeeds_with_valid_admin_session(self):
        with patch("live_voice.create_live_session", return_value={
            "interactionId": "live-1", "authToken": "temp-live-token", "model": "gemini-live-1"
        }) as create_session:
            status, _, raw = self.open(
                "/api/live/session", method="POST",
                data=b'{"voice":"Aoede"}',
                headers=self.live_session_headers())
        body = json.loads(raw.decode("utf-8"))
        self.assertEqual(status, 201)
        self.assertEqual(body["authToken"], "temp-live-token")
        create_session.assert_called_once()

    def test_live_session_has_a_tighter_rate_limit_than_public_chat(self):
        headers = self.live_session_headers()
        with patch("live_voice.create_live_session", return_value={"interactionId": "i", "authToken": "t", "model": "m"}):
            statuses = []
            for _ in range(servidor.LIVE_SESSION_RATE_LIMIT + 1):
                status, _, raw = self.open(
                    "/api/live/session", method="POST",
                    data=b'{"voice":"Aoede"}',
                    headers=headers)
                statuses.append(status)
        self.assertEqual(statuses[:servidor.LIVE_SESSION_RATE_LIMIT],
                         [201] * servidor.LIVE_SESSION_RATE_LIMIT)
        self.assertEqual(statuses[-1], 429)
        self.assertIn("voz ao vivo", json.loads(raw.decode("utf-8"))["error"])

    def test_mcp_and_gpu_worker_routes_are_rate_limited(self):
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer mcp-hardening-secret",
        }
        last_status = None
        for _ in range(servidor.WORKER_RATE_LIMIT + 1):
            last_status, _, _ = self.open("/mcp", method="POST", data=payload, headers=headers)
        self.assertEqual(last_status, 429)

        with servidor.WORKER_RATE_LOCK:
            servidor.WORKER_RATE_BUCKETS.clear()
        worker_headers = {
            "Content-Type": "application/json",
            "X-Alex-GPU-Token": "wrong-token",
        }
        last_status = None
        for _ in range(servidor.WORKER_RATE_LIMIT + 1):
            last_status, _, raw = self.open(
                "/api/creative/gpu/worker/heartbeat", method="POST",
                data=b'{"worker_id":"w1"}', headers=worker_headers)
        self.assertEqual(last_status, 429)

    def test_gpu_worker_rejects_token_of_different_length_without_server_error(self):
        status, _, raw = self.open(
            "/api/creative/gpu/worker/heartbeat", method="POST",
            data=b'{"worker_id":"w1"}',
            headers={"Content-Type": "application/json", "X-Alex-GPU-Token": "x"})
        self.assertEqual(status, 401)
        self.assertIn("Credencial de worker inválida", raw.decode("utf-8"))

    def test_private_editor_post_rejects_cross_site_origin(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        body = ("session_token=" + token).encode("utf-8")
        status, _, raw = self.open(
            "/api/private-character-editor", method="POST", data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://attacker.example",
            })
        self.assertEqual(status, 403)
        self.assertIn("Origem", raw.decode("utf-8"))

    def test_private_editor_post_accepts_same_origin_session(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        body = ("session_token=" + token).encode("utf-8")
        status, headers, raw = self.open(
            "/api/private-character-editor", method="POST", data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "http://" + self.host,
            })
        self.assertEqual(status, 200)
        self.assertIn(b"Editor 3D", raw)
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")

    def test_private_editor_invalid_session_triggers_progressive_lockout(self):
        body = b"session_token=invalid.token.value"
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        last_status = None
        last_raw = b""
        for _ in range(6):
            last_status, _, last_raw = self.open(
                "/api/private-character-editor", method="POST", data=body, headers=headers)
        self.assertEqual(last_status, 429)
        self.assertIn("Muitas tentativas", last_raw.decode("utf-8"))

    def test_origin_helper_allows_missing_origin_and_rejects_foreign_host(self):
        local = SimpleNamespace(headers={"Host": "alex.example"})
        self.assertTrue(servidor.origin_matches_request_host(local))
        foreign = SimpleNamespace(headers={"Host": "alex.example", "Origin": "https://evil.example"})
        self.assertFalse(servidor.origin_matches_request_host(foreign))
        same = SimpleNamespace(headers={"Host": "alex.example", "Origin": "https://alex.example"})
        self.assertTrue(servidor.origin_matches_request_host(same))


if __name__ == "__main__":
    unittest.main()
