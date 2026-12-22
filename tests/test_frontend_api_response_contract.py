"""Frontend API client contract tests for strict JSON parsing."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class FrontendApiResponseContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "index.html").read_text(encoding="utf-8")

    def test_shared_parser_detects_html_redirects_and_invalid_content_types(self):
        self.assertIn("async function readApiJson(response,context='servidor',allowHttpError=false)", self.html)
        self.assertIn("esperado JSON, recebido HTML", self.html)
        self.assertIn("application/json", self.html)
        self.assertIn("response.redirected", self.html)
        self.assertIn("JSON malformado recebido do servidor", self.html)

    def test_admin_requests_use_the_shared_parser(self):
        self.assertIn("return await readApiJson(response,path);", self.html)
        self.assertIn("const data=await readApiJson(r,'Autenticação administrativa');", self.html)

    def test_frontend_api_paths_have_backend_route_declarations(self):
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        frontend_literals = re.findall(r"""[\"'\\x60](/api/[^\"'\\x60\\s]*)""", self.html)
        frontend_paths = {
            match.split("?", 1)[0].rstrip("/")
            for match in frontend_literals
            if "${" not in match
        }
        backend_paths = {
            match.rstrip("/")
            for match in re.findall(r"""[\"'](/api/[A-Za-z0-9_/?=&${}.-]+)[\"']""", server)
        }
        missing = sorted(frontend_paths - backend_paths)
        self.assertEqual(missing, [], "Frontend API paths without backend literals: " + ", ".join(missing))

    def test_no_direct_response_json_parsing_remains_in_main_frontend(self):
        self.assertIsNone(re.search(r"\b(?:response|r|sr)\.json\s*\(", self.html))


if __name__ == "__main__":
    unittest.main()
