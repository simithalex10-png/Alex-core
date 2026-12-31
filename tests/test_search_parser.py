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

BING_PAGE = """
<li class="b_algo"><h2><a href="https://www.bing.com/ck/a?u=a1aHR0cHM6Ly9yZW5kZXIuY29tL2RvY3MvcG9zdGdyZXNxbA">Render Postgres</a></h2>
<p class="b_lineclamp2">Bancos PostgreSQL gerenciados.</p></li>
"""


class SearchParserTests(unittest.TestCase):
    def setUp(self):
        servidor.clear_search_cache()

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

    def test_search_web_uses_html_results_with_browser_headers(self):
        with patch("servidor.urllib.request.urlopen") as urlopen:
            response = urlopen.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = HTML_PAGE.encode("utf-8")
            results = servidor.search_web("manual")
        request = urlopen.call_args[0][0]
        self.assertEqual(results[0]["url"], "https://docs.example/manual")
        self.assertIn("html.duckduckgo.com", request.full_url)
        self.assertIn("Chrome/", request.get_header("User-agent"))

    def test_search_web_falls_back_when_html_is_challenged(self):
        responses = [
            (202, CHALLENGE_PAGE.encode("utf-8")),
            (200, LITE_PAGE.encode("utf-8")),
        ]

        def fake_urlopen(request, timeout=12):
            status, body = responses.pop(0)

            class Ctx:
                def __enter__(self_inner):
                    return self_inner

                def __exit__(self_inner, *args):
                    return False

                def read(self_inner, _limit):
                    return body

            ctx = Ctx()
            ctx.status = status
            return ctx

        with patch("servidor.urllib.request.urlopen", side_effect=fake_urlopen):
            results = servidor.search_web("recebimento")
        self.assertEqual(results[0]["url"], "https://example.com/pop")

    def test_challenge_status_is_treated_as_blocked(self):
        self.assertTrue(servidor.search_page_blocked(CHALLENGE_PAGE, 202))
        self.assertFalse(servidor.search_page_blocked(HTML_PAGE, 200))

    def test_bing_results_decode_redirect_urls(self):
        results = servidor.parse_bing_results(BING_PAGE)
        self.assertEqual(results[0]["url"], "https://render.com/docs/postgresql")
        self.assertEqual(results[0]["title"], "Render Postgres")
        self.assertIn("PostgreSQL", results[0]["snippet"])

    def test_search_web_falls_back_to_bing_when_duckduckgo_is_challenged(self):
        responses = [
            (202, CHALLENGE_PAGE.encode("utf-8")),
            (202, CHALLENGE_PAGE.encode("utf-8")),
            (200, BING_PAGE.encode("utf-8")),
        ]

        def fake_urlopen(request, timeout=12):
            status, body = responses.pop(0)

            class Ctx:
                def __enter__(self_inner):
                    return self_inner

                def __exit__(self_inner, *args):
                    return False

                def read(self_inner, _limit):
                    return body

            ctx = Ctx()
            ctx.status = status
            return ctx

        with patch("servidor.urllib.request.urlopen", side_effect=fake_urlopen):
            results = servidor.search_web("postgres")
        self.assertEqual(results[0]["url"], "https://render.com/docs/postgresql")

    def test_search_web_reuses_cached_results(self):
        with patch("servidor.urllib.request.urlopen") as urlopen:
            response = urlopen.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = HTML_PAGE.encode("utf-8")
            first = servidor.search_web("manual")
            calls_after_first = urlopen.call_count
            second = servidor.search_web("manual")
        self.assertEqual(first, second)
        self.assertEqual(calls_after_first, 1)
        self.assertEqual(urlopen.call_count, 1)


if __name__ == "__main__":
    unittest.main()
