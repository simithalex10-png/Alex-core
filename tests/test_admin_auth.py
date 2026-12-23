"""Security tests for administrator password hashing and session revocation."""
import os
import unittest
from unittest.mock import patch

from argon2 import PasswordHasher

import servidor


class AdminPasswordAuthTests(unittest.TestCase):
    def test_argon2id_hash_accepts_only_the_matching_password(self):
        password_hash = PasswordHasher().hash("test-only-admin-secret")
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_ACCESS_PASSWORD": "legacy-password-must-not-win",
        }, clear=False):
            self.assertTrue(servidor.verify_admin_password("test-only-admin-secret"))
            self.assertFalse(servidor.verify_admin_password("legacy-password-must-not-win"))
            self.assertFalse(servidor.verify_admin_password("wrong-password"))

    def test_legacy_plaintext_password_is_rejected_even_when_configured(self):
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": "",
            "ALEX_ACCESS_PASSWORD": "legacy-test-secret",
        }, clear=False):
            self.assertFalse(servidor.verify_admin_password("legacy-test-secret"))

    def test_password_hash_change_invalidates_existing_admin_sessions(self):
        first_hash = PasswordHasher().hash("first-test-secret")
        second_hash = PasswordHasher().hash("second-test-secret")
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": first_hash, "ALEX_SESSION_SIGNING_KEY": "k" * 64}, clear=False):
            token = servidor.create_admin_session_token(servidor.admin_session_signing_secret(), issued_at=1_800_000_000)
            self.assertTrue(servidor.validate_admin_session_token(token, servidor.admin_session_signing_secret(), now=1_800_000_001))
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": second_hash, "ALEX_SESSION_SIGNING_KEY": "test-only-session-signing-key"}, clear=False):
            self.assertFalse(servidor.validate_admin_session_token(token, servidor.admin_session_signing_secret(), now=1_800_000_001))

    def test_handler_accepts_session_signed_with_derived_server_key(self):
        password_hash = PasswordHasher().hash("session-test-secret")
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_ACCESS_PASSWORD": "",
            "ALEX_SESSION_SIGNING_KEY": "s" * 64,
        }, clear=False):
            signing_secret = servidor.admin_session_signing_secret()
            issued_at = 1_800_000_000
            token = servidor.create_admin_session_token(signing_secret, issued_at=issued_at)
            request = type("Request", (), {
                "headers": {"X-Alex-Session": token},
                "path": "/api/admin/private/conversation",
            })()
            with patch("servidor.time.time", return_value=issued_at):
                self.assertTrue(servidor.validate_admin_session_token(token, signing_secret))
                self.assertTrue(servidor.Handler.authorized(request))
                request.headers = {"X-Alex-Session": "invalid.token"}
                self.assertFalse(servidor.Handler.authorized(request))

    def test_frieren_namespace_cannot_be_used_as_private_memory(self):
        with self.assertRaises(ValueError):
            servidor.private_memory_context("frieren-default", "test")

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
        self.assertFalse(servidor.validate_admin_session_token("1.!!!!." + "0" * 64, secret, now=1001))

    def test_admin_login_attempt_is_audited_without_recording_password(self):
        from types import SimpleNamespace
        password_hash = PasswordHasher().hash("session-test-secret")
        handler = SimpleNamespace(
            headers={"X-Alex-Password": "plaintext-secret"},
            path="/api/status",
            command="POST",
            client_address=("203.0.113.11", 12345),
        )
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "s" * 64,
        }, clear=True):
            with patch("servidor.verify_admin_password", return_value=True):
                with patch("servidor.record_auth_attempt"):
                    with patch("servidor.record_security_audit") as audit:
                        self.assertTrue(servidor.Handler.authorized(handler))
        audit.assert_called_once_with("admin_login", "success", "203.0.113.11", "/api/status", "POST")
        self.assertNotIn("plaintext-secret", repr(audit.call_args))

    def test_require_access_fails_closed_when_session_signing_key_is_missing(self):
        from types import SimpleNamespace
        password_hash = PasswordHasher().hash("session-test-secret")
        handler = SimpleNamespace(
            headers={"X-Alex-Password": "session-test-secret"},
            path="/api/status",
            command="POST",
            client_address=("203.0.113.12", 12345),
            authorized=lambda: False,
            send_json=lambda status, body: setattr(handler, "response", (status, body)),
        )
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "short",
        }, clear=True):
            with patch("servidor.record_security_audit"):
                self.assertFalse(servidor.Handler.require_access(handler))
        self.assertEqual(handler.response[0], 503)
        self.assertIn("ALEX_SESSION_SIGNING_KEY", handler.response[1]["error"])

    def test_unauthenticated_admin_api_requests_trigger_progressive_lockout(self):
        from types import SimpleNamespace
        password_hash = PasswordHasher().hash("session-test-secret")
        handler = SimpleNamespace(
            headers={},
            path="/api/admin/private/conversation",
            command="GET",
            client_address=("203.0.113.13", 12345),
            authorized=lambda: False,
            send_json=lambda status, body: setattr(handler, "response", (status, body)),
        )
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "s" * 64,
        }, clear=True):
            with patch.dict(servidor.AUTH_FAILURES, {}, clear=True):
                with patch("servidor.record_security_audit"):
                    for _ in range(5):
                        self.assertFalse(servidor.Handler.require_access(handler))
                        self.assertEqual(handler.response[0], 401)
                    self.assertFalse(servidor.Handler.require_access(handler))
                    self.assertEqual(handler.response[0], 429)

    def test_missing_or_invalid_hash_fails_closed(self):
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": "not-an-argon2-hash", "ALEX_ACCESS_PASSWORD": ""}, clear=False):
            self.assertFalse(servidor.verify_admin_password("anything"))
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": "", "ALEX_ACCESS_PASSWORD": ""}, clear=False):
            self.assertFalse(servidor.verify_admin_password("anything"))

    def test_weak_argon2id_parameters_are_rejected(self):
        weak_hash = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash("weak-test-secret")
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": weak_hash,
            "ALEX_SESSION_SIGNING_KEY": "k" * 64,
        }, clear=False):
            self.assertFalse(servidor.verify_admin_password("weak-test-secret"))

    def test_short_dedicated_session_key_fails_closed(self):
        password_hash = PasswordHasher().hash("test-only-admin-secret")
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "too-short",
        }, clear=False):
            self.assertEqual(servidor.admin_session_signing_secret(), "")

    def test_missing_dedicated_session_key_fails_closed(self):
        password_hash = PasswordHasher().hash("test-only-admin-secret")
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_SESSION_SIGNING_KEY": "",
        }, clear=False):
            self.assertEqual(servidor.admin_session_signing_secret(), "")


if __name__ == "__main__":
    unittest.main()
