import os
import unittest
from unittest.mock import patch

import image_engine
import creative_orchestrator


class ImageEngineTests(unittest.TestCase):
    def test_default_gemini_image_model_uses_current_image_model(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False):
            with patch.object(image_engine, "_post_json", return_value={
                "candidates": [{"content": {"parts": [{"inlineData": {
                    "mimeType": "image/png", "data": "AA=="
                }}]}}]
            }) as request:
                image_engine._gemini_image("A test image")
        self.assertIn("/models/gemini-3.1-flash-image:generateContent", request.call_args.args[0])
        self.assertNotIn("key=", request.call_args.args[0])
        self.assertEqual(request.call_args.args[2]["x-goog-api-key"], "test-key")

    def test_gemini_vision_judge_sends_api_key_in_header(self):
        candidates = [
            {"image": "data:image/png;base64,YQ=="},
            {"image": "data:image/png;base64,Yg=="},
        ]
        response = {"candidates": [{"content": {"parts": [{"text": '{"winner":1,"reason":"better match"}'}]}}]}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "vision-test-key"}, clear=True):
            with patch.object(image_engine, "_post_json", return_value=response) as request:
                winner, reason = creative_orchestrator._judge(image_engine, "test brief", candidates)
        self.assertEqual(winner, 1)
        self.assertEqual(reason, "better match")
        self.assertNotIn("key=", request.call_args.args[0])
        self.assertEqual(request.call_args.args[2]["x-goog-api-key"], "vision-test-key")

    def test_empty_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            image_engine.generate_image(" ")

    def test_oversized_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            image_engine.generate_image("x" * 5001)

    def test_missing_providers_is_reported(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "Configure ao menos um provedor"):
                image_engine.generate_image("A city at sunset")

    def test_gemini_is_used_when_configured(self):
        expected = {"image": "data:image/png;base64,abc", "provider": "gemini", "model": "test-model"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch.object(image_engine, "_gemini_image", return_value=expected) as generate:
                result = image_engine.generate_image("A city at sunset")
        self.assertEqual(result["image"], expected["image"])
        generate.assert_called_once()

    def test_adult_private_domain_context_is_added_before_provider_call(self):
        expected = {"image": "data:image/png;base64,abc", "provider": "gemini", "model": "test-model"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("creative_core.build_creative_context", return_value="PRIVATE ADULT CONTEXT"):
                with patch.object(image_engine, "_gemini_image", return_value=expected) as generate:
                    result = image_engine.generate_image("Adult fictional character", domain="adult_private")
        self.assertEqual(result["image"], expected["image"])
        self.assertIn("PRIVATE ADULT CONTEXT", generate.call_args.args[0])
        self.assertIn("Adult fictional character", generate.call_args.args[0])

    def test_openai_is_fallback_when_gemini_fails(self):
        expected = {"image": "data:image/png;base64,xyz", "provider": "openai", "model": "test-model"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key", "OPENAI_API_KEY": "test-openai"}, clear=True):
            with patch.object(image_engine, "_gemini_image", side_effect=RuntimeError("temporary failure")):
                with patch.object(image_engine, "_openai_image", return_value=expected) as fallback:
                    result = image_engine.generate_image("A city at sunset")
        self.assertEqual(result["image"], expected["image"])
        self.assertIn("openai", result["orchestration"]["providers_used"])
        fallback.assert_called_once()


if __name__ == "__main__":
    unittest.main()
