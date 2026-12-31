"""Testes unitários da base de autenticação multiusuário."""
import os
import unittest
from unittest.mock import patch

import user_accounts


class UserAccountValidationTests(unittest.TestCase):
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

    def test_authentication_rejects_malformed_or_tampered_tokens(self):
        with patch.dict(os.environ, {"ALEX_USER_SESSION_SIGNING_KEY": "x" * 48}, clear=False):
            self.assertIsNone(user_accounts.authenticate(""))
            self.assertIsNone(user_accounts.authenticate("not-a-token"))
            self.assertIsNone(user_accounts.authenticate("abc.def"))

    def test_revoke_rejects_invalid_input(self):
        self.assertFalse(user_accounts.revoke(""))
        self.assertFalse(user_accounts.revoke("x" * 3000))


if __name__ == "__main__":
    unittest.main()
