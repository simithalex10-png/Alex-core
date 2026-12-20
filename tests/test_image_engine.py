import os
import unittest
from unittest.mock import patch

import image_engine


class ImageEngineTests(unittest.TestCase):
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


    def test_gemini_image_uses_current_model_and_falls_back_when_model_is_missing(self):
        expected = {"image": "data:image/png;base64,abc", "provider": "gemini", "model": "gemini-2.5-flash-image"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch.object(image_engine, "_gemini_image_once",
                              side_effect=[RuntimeError("HTTP 404: model not found"), expected]) as generate:
                result = image_engine._gemini_image("A city at sunset")
        self.assertEqual(result["model"], "gemini-2.5-flash-image")
        self.assertEqual(generate.call_args_list[0].args[3], "gemini-3.1-flash-image")
        self.assertEqual(generate.call_args_list[1].args[3], "gemini-2.5-flash-image")

    def test_gemini_image_exposes_quota_failure_without_silent_success(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch.object(image_engine, "_gemini_image_once",
                              side_effect=RuntimeError("HTTP 429: RESOURCE_EXHAUSTED")) as generate:
                with self.assertRaisesRegex(RuntimeError, "cota de geração de imagens Gemini"):
                    image_engine._gemini_image("A city at sunset")
        generate.assert_called_once()

    def test_gemini_image_uses_current_model_and_falls_back_when_model_is_missing(self):
        expected = {"image": "data:image/png;base64,abc", "provider": "gemini", "model": "gemini-2.5-flash-image"}
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch.object(image_engine, "_gemini_image_once",
                              side_effect=[RuntimeError("HTTP 404: model not found"), expected]) as generate:
                result = image_engine._gemini_image("A city at sunset")
        self.assertEqual(result["model"], "gemini-2.5-flash-image")
        self.assertEqual(generate.call_args_list[0].args[3], "gemini-3.1-flash-image")
        self.assertEqual(generate.call_args_list[1].args[3], "gemini-2.5-flash-image")

    def test_gemini_image_exposes_quota_failure_without_silent_success(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch.object(image_engine, "_gemini_image_once",
                              side_effect=RuntimeError("HTTP 429: RESOURCE_EXHAUSTED")) as generate:
                with self.assertRaisesRegex(RuntimeError, "cota de geração de imagens Gemini"):
                    image_engine._gemini_image("A city at sunset")
        generate.assert_called_once()

if __name__ == "__main__":
    unittest.main()
