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

    def test_legacy_password_is_supported_only_when_hash_is_absent(self):
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": "",
            "ALEX_ACCESS_PASSWORD": "legacy-test-secret",
        }, clear=False):
            self.assertTrue(servidor.verify_admin_password("legacy-test-secret"))
            self.assertFalse(servidor.verify_admin_password("incorrect"))

    def test_password_hash_change_invalidates_existing_admin_sessions(self):
        first_hash = PasswordHasher().hash("first-test-secret")
        second_hash = PasswordHasher().hash("second-test-secret")
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": first_hash, "ALEX_SESSION_SIGNING_KEY": "test-only-session-signing-key"}, clear=False):
            token = servidor.create_admin_session_token(servidor.admin_session_signing_secret(), issued_at=1_800_000_000)
            self.assertTrue(servidor.validate_admin_session_token(token, servidor.admin_session_signing_secret(), now=1_800_000_001))
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": second_hash, "ALEX_SESSION_SIGNING_KEY": "test-only-session-signing-key"}, clear=False):
            self.assertFalse(servidor.validate_admin_session_token(token, servidor.admin_session_signing_secret(), now=1_800_000_001))

    def test_handler_accepts_session_signed_with_derived_server_key(self):
        password_hash = PasswordHasher().hash("session-test-secret")
        with patch.dict(os.environ, {
            "ALEX_ACCESS_PASSWORD_HASH": password_hash,
            "ALEX_ACCESS_PASSWORD": "",
            "ALEX_SESSION_SIGNING_KEY": "separate-test-signing-key",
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

    def test_missing_or_invalid_hash_fails_closed(self):
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": "not-an-argon2-hash", "ALEX_ACCESS_PASSWORD": ""}, clear=False):
            self.assertFalse(servidor.verify_admin_password("anything"))
        with patch.dict(os.environ, {"ALEX_ACCESS_PASSWORD_HASH": "", "ALEX_ACCESS_PASSWORD": ""}, clear=False):
            self.assertFalse(servidor.verify_admin_password("anything"))


if __name__ == "__main__":
    unittest.main()
