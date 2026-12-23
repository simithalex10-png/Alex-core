"""Integration regression for Argon2id admin session bootstrap."""
import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from argon2 import PasswordHasher
import servidor


class AdminSessionBootstrapIntegrationTests(unittest.TestCase):
    def test_argon2_bootstrap_token_authorizes_protected_route_with_signing_key(self):
        password = "integration-only-admin-password"
        password_hash = PasswordHasher().hash(password)
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_ACCESS_PASSWORD": "",
            "ALEX_SESSION_SIGNING_KEY": "integration-only-independent-signing-secret",
            "DATABASE_URL": "",
        }, clear=False), patch("servidor.ollama_request", side_effect=RuntimeError("offline")):
            with servidor.CHAT_RATE_LOCK:
                servidor.CHAT_RATE_BUCKETS.clear()
            server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = "http://127.0.0.1:" + str(server.server_port)
            try:
                bootstrap = urllib.request.Request(
                    base + "/api/status",
                    headers={"X-Alex-Password": password, "Accept": "application/json"},
                )
                with urllib.request.urlopen(bootstrap, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    token = json.loads(response.read().decode("utf-8"))["session_token"]
                protected = urllib.request.Request(
                    base + "/api/omnibrain/models",
                    headers={"X-Alex-Session": token, "Accept": "application/json"},
                )
                with urllib.request.urlopen(protected, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn("models", json.loads(response.read().decode("utf-8")))
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
