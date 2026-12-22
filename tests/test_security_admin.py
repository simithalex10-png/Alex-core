"""Security regression tests for administrative auth and private data boundaries."""
import inspect
import unittest
from unittest.mock import patch

import servidor


class AdminAuthenticationTests(unittest.TestCase):
    def setUp(self):
        servidor.AUTH_FAILURES.clear()

    def test_argon2id_is_required_and_valid_hash_is_accepted(self):
        password_hash = servidor._ADMIN_PASSWORD_HASHER.hash("correct-horse-battery")
        with patch.dict("os.environ", {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_ACCESS_PASSWORD": "legacy-password",
        }, clear=True):
            self.assertEqual(servidor.admin_password_credential(), ("argon2id", password_hash))
            self.assertTrue(servidor.verify_admin_password("correct-horse-battery"))
            self.assertFalse(servidor.verify_admin_password("wrong-password"))

    def test_non_argon2id_hash_weak_work_factor_and_oversized_password_are_rejected(self):
        with patch.dict("os.environ", {"ALEX_ACCESS_PASSWORD_HASH": "not-a-hash"}, clear=True):
            self.assertFalse(servidor.verify_admin_password("anything"))
        weak_hash = servidor.PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash("secret")
        with patch.dict("os.environ", {"ALEX_ACCESS_PASSWORD_HASH": weak_hash}, clear=True):
            self.assertFalse(servidor.verify_admin_password("secret"))
        password_hash = servidor._ADMIN_PASSWORD_HASHER.hash("secret")
        with patch.dict("os.environ", {"ALEX_ACCESS_PASSWORD_HASH": password_hash}, clear=True):
            self.assertFalse(servidor.verify_admin_password("x" * 1025))

    def test_legacy_plaintext_is_disabled_unless_explicitly_enabled(self):
        with patch.dict("os.environ", {"ALEX_ACCESS_PASSWORD": "legacy-password"}, clear=True):
            self.assertEqual(servidor.admin_password_credential(), ("", ""))
            self.assertFalse(servidor.verify_admin_password("legacy-password"))
        with patch.dict("os.environ", {
            "ALEX_ACCESS_PASSWORD": "legacy-password",
            "ALEX_ALLOW_LEGACY_PASSWORD": "true",
        }, clear=True):
            self.assertTrue(servidor.verify_admin_password("legacy-password"))

    def test_session_requires_dedicated_signing_secret_of_at_least_32_chars(self):
        password_hash = servidor._ADMIN_PASSWORD_HASHER.hash("secret")
        with patch.dict("os.environ", {"ALEX_ACCESS_PASSWORD_HASH": password_hash}, clear=True):
            self.assertEqual(servidor.admin_session_signing_secret(), "")
        with patch.dict("os.environ", {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "short",
        }, clear=True):
            self.assertEqual(servidor.admin_session_signing_secret(), "")
        with patch.dict("os.environ", {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "s" * 64,
        }, clear=True):
            self.assertTrue(servidor.admin_session_signing_secret())

    def test_handler_validates_sessions_with_the_same_derived_key_used_for_issuance(self):
        from types import SimpleNamespace
        password_hash = servidor._ADMIN_PASSWORD_HASHER.hash("secret")
        environment = {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "k" * 64,
        }
        with patch.dict("os.environ", environment, clear=True):
            derived = servidor.admin_session_signing_secret()
            valid = servidor.create_admin_session_token(derived)
            handler = SimpleNamespace(
                headers={"X-Alex-Session": valid},
                path="/api/admin/chat",
                command="GET",
                client_address=("203.0.113.10", 12345),
            )
            self.assertTrue(servidor.Handler.authorized(handler))
            wrong_key_token = servidor.create_admin_session_token(password_hash)
            handler.headers = {"X-Alex-Session": wrong_key_token}
            self.assertFalse(servidor.Handler.authorized(handler))

    def test_session_token_has_random_nonce_and_is_bound_to_secret_and_expiry(self):
        secret = "session-signing-secret"
        token_one = servidor.create_admin_session_token(secret, issued_at=1000)
        token_two = servidor.create_admin_session_token(secret, issued_at=1000)
        self.assertNotEqual(token_one, token_two)
        self.assertTrue(servidor.validate_admin_session_token(token_one, secret, now=1001))
        self.assertFalse(servidor.validate_admin_session_token(token_one, "wrong-secret", now=1001))
        self.assertFalse(servidor.validate_admin_session_token(token_one, secret, now=1000 + 28801))
        self.assertFalse(servidor.validate_admin_session_token(token_one + ".extra", secret, now=1001))
        self.assertFalse(servidor.validate_admin_session_token("1.bad.bad", secret, now=1001))

    def test_auth_failures_trigger_progressive_lockout_and_success_resets_it(self):
        for _ in range(4):
            self.assertEqual(servidor.record_auth_attempt("203.0.113.7", False, now=100), 0)
        self.assertEqual(servidor.record_auth_attempt("203.0.113.7", False, now=100), 60)
        self.assertEqual(servidor.auth_lockout_remaining("203.0.113.7", now=101), 59)
        servidor.record_auth_attempt("203.0.113.7", True, now=102)
        self.assertEqual(servidor.auth_lockout_remaining("203.0.113.7", now=103), 0)

    def test_private_memory_context_rejects_public_frieren_namespace_aliases(self):
        with self.assertRaises(ValueError):
            servidor.private_memory_context("frieren-default", "hello")
        with self.assertRaises(ValueError):
            servidor.private_memory_context("admin", "hello")

    def test_public_frieren_route_does_not_load_private_conversation_history(self):
        source = inspect.getsource(servidor.Handler.do_POST)
        self.assertIn('if request_path == "/api/admin/adult/chat":', source)
        self.assertIn('save_private_conversation("admin_adult_chat"', source)
        self.assertIn('if request_path == "/api/admin/chat":', source)
        self.assertIn('save_private_conversation("admin_creator_chat"', source)
        self.assertNotIn("get_private_conversation(", source[source.index("if request_path == \"/api/frieren/action\""):source.index("if request_path == \"/api/voice/synthesize\"")])

    
    def test_private_admin_routes_reject_requests_before_processing_without_session(self):
        from types import SimpleNamespace
        import io
        for route in ("/api/admin/adult/chat", "/api/admin/chat", "/api/voice/synthesize"):
            responses = []
            payload = b'{"message":"test"}'
            fake = SimpleNamespace(
                path=route,
                headers={"Content-Length": str(len(payload))},
                rfile=io.BytesIO(payload),
                require_access=lambda: False,
                send_json=lambda status, body: responses.append((status, body)),
                allow_chat_request=lambda: True,
            )
            servidor.Handler.do_POST(fake)
            self.assertEqual(responses[0][0], 401, route)

    def test_private_conversation_read_requires_server_authorization(self):
        from types import SimpleNamespace
        responses = []
        fake = SimpleNamespace(
            path="/api/admin/private/conversation?environment=admin_adult_chat",
            require_access=lambda: False,
            send_json=lambda status, body: responses.append((status, body)),
        )
        servidor.Handler.do_GET(fake)
        self.assertEqual(responses[0][0], 401)

    def test_security_audit_api_does_not_accept_or_store_request_bodies(self):
        source = inspect.getsource(servidor.record_security_audit)
        self.assertIn("alex_security_audit", source)
        self.assertNotIn("request_body", source)
        self.assertNotIn("session_token", source)
        self.assertNotIn("password", source.lower())


if __name__ == "__main__":
    unittest.main()
