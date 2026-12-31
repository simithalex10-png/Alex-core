"""Parser e fallback da pesquisa pública."""
import unittest
from unittest.mock import patch

import servidor


LITE_PAGE = """
<a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fpop&amp;rut=abc" class='result-link'>POP de recebimento</a>
<td class='result-snippet'>Procedimento oficial de conferência.</td>
<a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fqualidade" class='result-link'>Indicadores de qualidade</a>
<td class='result-snippet'>Painel com metas mensais.</td>
"""

HTML_PAGE = """
<a class="result__a" href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.example%2Fmanual">Manual operacional</a>
<a class="result__snippet">Versão vigente do manual.</a>
"""

CHALLENGE_PAGE = """
<html><body><form id="img-form" action="//duckduckgo.com/anomaly.js">challenge</form></body></html>
"""


class SearchParserTests(unittest.TestCase):
    def test_lite_results_decode_protocol_relative_redirects(self):
        results = servidor.parse_search_results(LITE_PAGE)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]["url"], "https://example.com/pop")
        self.assertEqual(results[0]["title"], "POP de recebimento")
        self.assertIn("conferência", results[0]["snippet"])

    def test_classic_html_results_still_parse(self):
        results = servidor.parse_search_results(HTML_PAGE)
        self.assertEqual(results[0]["url"], "https://docs.example/manual")
        self.assertEqual(results[0]["title"], "Manual operacional")

    def test_challenge_page_yields_no_results(self):
        self.assertEqual(servidor.parse_search_results(CHALLENGE_PAGE), [])

    def test_search_web_uses_lite_results(self):
        with patch("servidor.urllib.request.urlopen") as urlopen:
            response = urlopen.return_value.__enter__.return_value
            response.read.return_value = LITE_PAGE.encode("utf-8")
            results = servidor.search_web("recebimento")
        self.assertEqual(results[0]["url"], "https://example.com/pop")
        self.assertIn("lite.duckduckgo.com", urlopen.call_args[0][0].full_url)

    def test_search_web_falls_back_when_lite_is_blocked(self):
        responses = [
            CHALLENGE_PAGE.encode("utf-8"),
            HTML_PAGE.encode("utf-8"),
        ]

        def fake_urlopen(request, timeout=12):
            class Ctx:
                def __enter__(self_inner):
                    return self_inner
                def __exit__(self_inner, *args):
                    return False
                def read(self_inner, _limit):
                    return responses.pop(0)
            return Ctx()

        with patch("servidor.urllib.request.urlopen", side_effect=fake_urlopen):
            results = servidor.search_web("manual")
        self.assertEqual(results[0]["title"], "Manual operacional")


if __name__ == "__main__":
    unittest.main()
