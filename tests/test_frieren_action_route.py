"""Regression tests for the public Frieren action endpoint routing."""
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import servidor


class FrierenActionRouteTests(unittest.TestCase):
    def test_public_action_route_is_registered_and_does_not_require_admin_session(self):
        responses = []
        auth_checks = []
        fake = SimpleNamespace(
            path="/api/frieren/action",
            headers={"Content-Length": str(len(b'{"message":"pesquise sobre astronomia"}'))},
            rfile=io.BytesIO(b'{"message":"pesquise sobre astronomia"}'),
            require_access=lambda: auth_checks.append(True) or False,
            allow_chat_request=lambda: True,
            send_json=lambda status, payload: responses.append((status, payload)),
        )
        with patch("frieren_actions.execute_message", return_value={"matched": True, "tool": "search_web", "result": {}}):
            servidor.Handler.do_POST(fake)

        self.assertEqual(auth_checks, [])
        self.assertEqual(responses[0][0], 200)
        self.assertTrue(responses[0][1]["matched"])
        self.assertEqual(responses[0][1]["tool"], "search_web")

    def test_public_action_endpoint_is_still_rate_limited(self):
        responses = []
        fake = SimpleNamespace(
            path="/api/frieren/action",
            headers={"Content-Length": str(len(b'{"message":"planeje um projeto"}'))},
            rfile=io.BytesIO(b'{"message":"planeje um projeto"}'),
            require_access=lambda: self.fail("public action must not require admin session"),
            allow_chat_request=lambda: False,
            send_json=lambda status, payload: responses.append((status, payload)),
        )
        servidor.Handler.do_POST(fake)
        self.assertEqual(responses[0][0], 429)


if __name__ == "__main__":
    unittest.main()
