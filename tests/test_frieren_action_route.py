"""HTTP integration coverage for Frieren's explicitly requested safe actions."""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import servidor


class FrierenActionRouteTests(unittest.TestCase):
    def test_public_safe_action_route_is_reachable_and_returns_executor_result(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        payload = json.dumps({"message": "pesquise sobre arquitetura de software"}).encode("utf-8")
        request = urllib.request.Request(
            "http://127.0.0.1:" + str(server.server_port) + "/api/frieren/action",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        expected = {"matched": True, "tool": "search_web", "result": {"results": []}}
        try:
            with patch("frieren_actions.execute_message", return_value=expected) as execute:
                with urllib.request.urlopen(request, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read().decode("utf-8")), expected)
                execute.assert_called_once_with("pesquise sobre arquitetura de software")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
