"""Validação da autenticação multiusuário."""
import hashlib
import hmac
import json
import os
import time
import unittest
from unittest.mock import patch

import user_accounts


class UserAccountValidationTests(unittest.TestCase):
    def test_password_hasher_name_matches_register_and_login(self):
        self.assertTrue(hasattr(user_accounts, "_Hasher"))
        self.assertFalse(hasattr(user_accounts, "_HASher"))

    def test_registration_rejects_weak_username_and_password_before_database_write(self):
        with patch.object(user_accounts, "ensure_schema"):
            with patch.dict(os.environ, {"ALEX_USER_REGISTRATION_CODE": "test-code"}, clear=False):
                with self.assertRaises(user_accounts.AccountError):
                    user_accounts.register("ab", "long-enough-password", "test-code")
                with self.assertRaises(user_accounts.AccountError):
                    user_accounts.register("valid_user", "short", "test-code")

    def test_registration_requires_configured_invitation_code(self):
        with patch.object(user_accounts, "ensure_schema"):
            with patch.dict(os.environ, {"ALEX_USER_REGISTRATION_CODE": ""}, clear=False):
                with self.assertRaises(user_accounts.AccountError):
                    user_accounts.register("valid_user", "long-enough-password", "anything")

    def test_authentication_rejects_malformed_or_tampered_tokens_without_database_access(self):
        with patch.dict(os.environ, {"ALEX_USER_SESSION_SIGNING_KEY": "x" * 48}, clear=False):
            with patch.object(user_accounts, "_connect") as connect:
                self.assertIsNone(user_accounts.authenticate(""))
                self.assertIsNone(user_accounts.authenticate("not-a-token"))
                self.assertIsNone(user_accounts.authenticate("abc.def"))
                connect.assert_not_called()

    def test_authentication_rejects_expired_signed_token_before_database_access(self):
        secret = "x" * 48
        payload = user_accounts._b64(json.dumps({
            "sub": "a3f9c6c2-0f63-4d83-a9a4-19f37d9e4f12",
            "sid": "2c49e7cb-9c92-4c50-8b5b-c8b2f75a8f15",
            "exp": int(time.time()) - 1,
        }, separators=(",", ":")).encode())
        signature = user_accounts._b64(
            hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest()
        )
        token = payload + "." + signature

        with patch.dict(os.environ, {"ALEX_USER_SESSION_SIGNING_KEY": secret}, clear=False):
            with patch.object(user_accounts, "_connect") as connect:
                self.assertIsNone(user_accounts.authenticate(token))
                connect.assert_not_called()

    def test_revoke_rejects_invalid_input_without_database_access(self):
        with patch.object(user_accounts, "ensure_schema") as ensure_schema:
            self.assertFalse(user_accounts.revoke(""))
            self.assertFalse(user_accounts.revoke("x" * 3000))
            self.assertFalse(user_accounts.revoke("not-a-token"))
            ensure_schema.assert_not_called()


if __name__ == "__main__":
    unittest.main()
