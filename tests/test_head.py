"""Integration tests for HTTP HEAD support."""
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import servidor


class HeadRequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = "http://127.0.0.1:%s" % cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_head_health_returns_get_headers_without_body(self):
        request = urllib.request.Request(self.url + "/health", method="HEAD")
        with urllib.request.urlopen(request, timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "application/json")
            self.assertEqual(response.read(), b"")

    def test_get_health_still_returns_json_body(self):
        with urllib.request.urlopen(self.url + "/health", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b'"status": "ok"', response.read())

    def test_head_static_page_includes_etag_without_body(self):
        request = urllib.request.Request(self.url + "/", method="HEAD")
        with urllib.request.urlopen(request, timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertTrue(response.headers.get("ETag"))
            self.assertEqual(response.read(), b"")


if __name__ == "__main__":
    unittest.main()
