import io
import base64
import json
import os
import unittest
import urllib.error
from unittest.mock import patch

import gemini_provider as gemini


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status
        self.headers = {}
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        if isinstance(self.payload, bytes):
            return self.payload
        return json.dumps(self.payload).encode("utf-8")


class GeminiProviderTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "GEMINI_API_KEY": "test-secret",
            "GEMINI_MODEL": "gemini-3.5-flash-lite",
            "GEMINI_TIMEOUT_SECONDS": "12",
        }, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def _success_requests(self, answer="Resposta Gemini"):
        return [
            (200, {"candidates": [{"content": {"parts": [{"text": answer}]}}],
                   "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 7}}, {}),
        ]

    def test_missing_key(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "Key.grmini": "", "gemini.ia": ""}):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(ctx.exception.category, "missing_key")

    def test_legacy_key_compatibility(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "Key.grmini": "legacy-secret"}):
            with patch.object(gemini, "_request", side_effect=self._success_requests()):
                answer, model, meta = gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(answer, "Resposta Gemini")
        self.assertEqual(model, "gemini-3.5-flash-lite")
        self.assertEqual(meta["result"], "success")

    def test_invalid_model_identifier(self):
        with self.assertRaises(gemini.GeminiProviderError) as ctx:
            gemini.chat([{"role": "user", "content": "oi"}], "../invalid")
        self.assertEqual(ctx.exception.category, "invalid_model")

    def test_retired_configured_model_falls_back_to_current_default(self):
        unavailable = gemini.GeminiProviderError(
            "model_unavailable", "Modelo descontinuado", 404, True
        )
        catalog = (200, {"models": [
            {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3.5-pro-preview", "supportedGenerationMethods": ["generateContent"]},
        ]}, {})
        generated = (200, {"candidates": [{"content": {"parts": [{"text": "Resposta após fallback"}]}}]}, {})
        with patch.dict(os.environ, {"GEMINI_MODEL": "gemini-retired-model"}):
            with patch.object(
                gemini, "_request",
                side_effect=[unavailable, catalog, generated],
            ) as request:
                answer, model, meta = gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(answer, "Resposta após fallback")
        self.assertEqual(model, "gemini-3.5-flash-lite")
        self.assertEqual(meta["model"], "gemini-3.5-flash-lite")
        self.assertEqual(request.call_count, 3)

    def test_model_catalog_without_generation_support_fails_clearly(self):
        unavailable = gemini.GeminiProviderError("model_unavailable", "Modelo removido", 404, True)
        catalog = (200, {"models": [
            {"name": "models/embedding-only", "supportedGenerationMethods": ["embedContent"]}
        ]}, {})
        with patch.object(gemini, "_request", side_effect=[unavailable, catalog]):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(ctx.exception.category, "model_unavailable")

    def test_timeout_falls_back_to_lighter_supported_model(self):
        timeout = gemini.GeminiProviderError("timeout", "Tempo esgotado", None, None)
        catalog = (200, {"models": [
            {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
        ]}, {})
        generated = (200, {"candidates": [{"content": {"parts": [{"text": "Resposta pelo Flash Lite"}]}}]}, {})
        with patch.dict(os.environ, {"GEMINI_MODEL": "gemini-3.8-flash"}):
            with patch.object(gemini, "_request", side_effect=[timeout, catalog, generated]) as request:
                answer, model, meta = gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(answer, "Resposta pelo Flash Lite")
        self.assertEqual(model, "gemini-3.5-flash-lite")
        self.assertEqual(meta["result"], "success")
        self.assertEqual(request.call_count, 3)

    def test_timeout_is_preserved_when_no_fallback_model_is_available(self):
        timeout = gemini.GeminiProviderError("timeout", "Tempo esgotado", None, None)
        catalog = (200, {"models": [
            {"name": "models/embedding-only", "supportedGenerationMethods": ["embedContent"]}
        ]}, {})
        with patch.object(gemini, "_request", side_effect=[timeout, catalog]):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(ctx.exception.category, "timeout")

    def test_configured_model_skips_full_catalog_lookup(self):
        with patch.object(gemini, "_request", side_effect=self._success_requests()) as request:
            gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(request.call_count, 1)
        self.assertTrue(request.call_args_list[0].args[0].endswith(":generateContent"))

    def test_valid_response_and_token_usage(self):
        with patch.object(gemini, "_request", side_effect=self._success_requests()):
            answer, model, meta = gemini.chat([
                {"role": "system", "content": "Seja breve"},
                {"role": "user", "content": "Olá"},
            ])
        self.assertEqual(answer, "Resposta Gemini")
        self.assertEqual(meta["input_tokens"], 11)
        self.assertEqual(meta["output_tokens"], 7)

    def test_empty_response(self):
        responses = [(200, {"candidates": []}, {})]
        with patch.object(gemini, "_request", side_effect=responses):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(ctx.exception.category, "empty_response")

    def test_blocked_response(self):
        responses = [(200, {"promptFeedback": {"blockReason": "SAFETY"}}, {})]
        with patch.object(gemini, "_request", side_effect=responses):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini.chat([{"role": "user", "content": "oi"}])
        self.assertEqual(ctx.exception.category, "blocked")

    def test_invalid_json_response(self):
        with patch("gemini_provider.urllib.request.urlopen", return_value=FakeResponse(b"not-json")):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini._request("https://example.test", "test-secret")
        self.assertEqual(ctx.exception.category, "invalid_response")

    def test_http_error_categories(self):
        cases = [(400, "malformed_request"), (401, "invalid_key"),
                 (403, "invalid_key"), (429, "rate_limit"),
                 (500, "provider_unavailable"), (503, "provider_unavailable")]
        for status, category in cases:
            body = json.dumps({"error": {"message": "test error"}}).encode()
            error = urllib.error.HTTPError("https://example.test", status, "error", {}, io.BytesIO(body))
            with patch("gemini_provider.urllib.request.urlopen", side_effect=error):
                with self.assertRaises(gemini.GeminiProviderError) as ctx:
                    gemini._request("https://example.test", "test-secret")
            self.assertEqual(ctx.exception.category, category)

    def test_http_400_invalid_api_key_is_classified_as_authentication(self):
        body = json.dumps({"error": {"message": "API key not valid", "status": "INVALID_ARGUMENT"}}).encode()
        error = urllib.error.HTTPError("https://example.test", 400, "error", {}, io.BytesIO(body))
        with patch("gemini_provider.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini._request("https://example.test", "test-secret")
        self.assertEqual(ctx.exception.category, "invalid_key")
        self.assertFalse(ctx.exception.authenticated)

    def test_timeout(self):
        with patch("gemini_provider.urllib.request.urlopen", side_effect=TimeoutError()):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini._request("https://example.test", "test-secret")
        self.assertEqual(ctx.exception.category, "timeout")

    def test_connection_error(self):
        with patch("gemini_provider.urllib.request.urlopen",
                   side_effect=urllib.error.URLError("offline")):
            with self.assertRaises(gemini.GeminiProviderError) as ctx:
                gemini._request("https://example.test", "test-secret")
        self.assertEqual(ctx.exception.category, "connection_error")

    def test_message_conversion_and_system_instruction(self):
        payload = gemini.convert_messages([
            {"role": "system", "content": "Regra A"},
            {"role": "user", "content": "Pergunta"},
            {"role": "assistant", "content": "Resposta anterior"},
        ])
        self.assertEqual(payload["systemInstruction"]["parts"][0]["text"], "Regra A")
        self.assertEqual(payload["contents"][0]["role"], "user")
        self.assertEqual(payload["contents"][1]["role"], "model")

    def test_missing_user_message_is_rejected(self):
        with self.assertRaises(gemini.GeminiProviderError) as ctx:
            gemini.convert_messages([{"role": "system", "content": "somente instrução"}])
        self.assertEqual(ctx.exception.category, "malformed_request")

    def test_convert_messages_preserves_inline_image(self):
        encoded = base64.b64encode(b"fake-image-bytes").decode("ascii")
        payload = gemini.convert_messages([{
            "role": "user",
            "content": [
                {"type": "text", "text": "Descreva esta foto."},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}},
            ],
        }])
        parts = payload["contents"][0]["parts"]
        self.assertEqual(parts[0], {"text": "Descreva esta foto."})
        self.assertEqual(parts[1]["inline_data"]["mime_type"], "image/jpeg")
        self.assertEqual(parts[1]["inline_data"]["data"], encoded)

    def test_convert_messages_rejects_invalid_image_data_url(self):
        with self.assertRaises(gemini.GeminiProviderError) as ctx:
            gemini.convert_messages([{
                "role": "user",
                "content": [{"type": "image_url", "image_url": {"url": "https://example.test/image.jpg"}}],
            }])
        self.assertEqual(ctx.exception.category, "malformed_request")

    def test_convert_messages_rejects_corrupt_image_base64(self):
        with self.assertRaises(gemini.GeminiProviderError) as ctx:
            gemini.convert_messages([{
                "role": "user",
                "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,%%%invalid%%%"} }],
            }])
        self.assertEqual(ctx.exception.category, "malformed_request")


if __name__ == "__main__":
    unittest.main()
