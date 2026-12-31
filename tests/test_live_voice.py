import unittest
from unittest.mock import patch

import live_voice


class LiveVoiceTests(unittest.TestCase):
    def test_interaction_payload_is_private_and_uses_brazilian_audio(self):
        with patch.dict("os.environ", {"GEMINI_LIVE_MODEL": "gemini-live-1"}):
            payload = live_voice.build_interaction_payload("Aoede", "Tom mais descontraído")
        self.assertFalse(payload["store"])
        self.assertEqual(payload["model"], "gemini-live-1")
        self.assertEqual(payload["generation_config"]["thinking_level"], "minimal")
        self.assertEqual(payload["generation_config"]["speech_config"][0]["language"], "pt-BR")
        self.assertEqual(payload["generation_config"]["speech_config"][0]["voice"], "Aoede")
        self.assertEqual(payload["input_audio_transcription"]["language_codes"], ["pt-BR"])
        self.assertEqual(payload["output_audio_transcription"]["language_codes"], ["pt-BR"])
        self.assertIn("português brasileiro", payload["system_instruction"])
        self.assertIn("Tom mais descontraído", payload["system_instruction"])

    def test_live_voice_identity_is_alex_core_not_a_fictional_character(self):
        instruction = live_voice.build_system_instruction()
        self.assertIn("Você é ALEX CORE", instruction)
        self.assertNotIn("Frieren", instruction)
        self.assertIn("português brasileiro", instruction)
        self.assertIn("Não adote identidade de personagem fictícia", instruction)

    def test_default_live_model_supports_multilingual_portuguese_sessions(self):
        with patch.dict("os.environ", {"GEMINI_LIVE_MODEL": ""}):
            payload = live_voice.build_interaction_payload("Aoede")
        self.assertEqual(payload["model"], "gemini-live-1")
        self.assertEqual(payload["generation_config"]["thinking_level"], "minimal")
        self.assertEqual(payload["generation_config"]["speech_config"][0]["language"], "pt-BR")

    def test_invalid_voice_id_is_rejected(self):
        with self.assertRaises(live_voice.LiveVoiceError):
            live_voice.build_interaction_payload("bad voice; injected")

    def test_missing_api_key_is_reported_without_network_call(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "", "Key.grmini": "", "gemini.ia": ""}, clear=False):
            with patch("urllib.request.urlopen") as urlopen:
                with self.assertRaises(live_voice.LiveVoiceError) as raised:
                    live_voice._request("/interactions")
        self.assertIn("não está configurada", str(raised.exception))
        urlopen.assert_not_called()

    def test_forbidden_live_access_explains_paid_tier_requirement(self):
        import io
        import urllib.error

        error_body = b'{"error":{"message":"access denied"}}'
        http_error = urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            403, "Forbidden", {}, io.BytesIO(error_body)
        )
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}):
            with patch("live_voice.urllib.request.urlopen", side_effect=http_error):
                with self.assertRaises(live_voice.LiveVoiceError) as raised:
                    live_voice._request("/interactions", method="POST", payload={"store": False})
        self.assertIn("plano pago", str(raised.exception))
        self.assertIn("faturamento", str(raised.exception))

    def test_unauthorized_live_key_is_not_misreported_as_paid_tier(self):
        import io
        import urllib.error

        http_error = urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com/v1beta/interactions",
            401, "Unauthorized", {}, io.BytesIO(b'{"error":{"message":"invalid key"}}')
        )
        with patch.dict("os.environ", {"GEMINI_API_KEY": "invalid-key"}):
            with patch("live_voice.urllib.request.urlopen", side_effect=http_error):
                with self.assertRaises(live_voice.LiveVoiceError) as raised:
                    live_voice._request("/interactions", method="POST", payload={"store": False})
        self.assertIn("foi recusada", str(raised.exception))
        self.assertNotIn("plano pago", str(raised.exception))

    def test_core_catalog_contains_real_female_voice_options(self):
        ids = {item["id"] for item in live_voice.FEMALE_CORE_VOICES}
        self.assertIn("Aoede", ids)
        self.assertIn("Kore", ids)
        self.assertIn("Gacrux", ids)
        self.assertTrue(all(item["gender"] == "female" for item in live_voice.FEMALE_CORE_VOICES))

    def test_voice_catalog_reports_real_provider_connection(self):
        with patch("live_voice._request", return_value={"voices": [
            {"voiceId": "Aoede", "gender": "female", "languageCodes": ["pt-BR"]},
            {"voiceId": "Puck", "gender": "male", "languageCodes": ["pt-BR"]},
        ]}):
            catalog = live_voice.get_female_voice_catalog()
        self.assertTrue(catalog["provider_connected"])
        self.assertEqual(catalog["catalog_source"], "api")
        self.assertEqual([item["id"] for item in catalog["voices"]], ["Aoede"])
        self.assertEqual(catalog["voices"][0]["language"], "pt-BR")

    def test_voice_catalog_marks_fallback_when_provider_is_unavailable(self):
        with patch("live_voice._request", side_effect=live_voice.LiveVoiceError("sem acesso")):
            catalog = live_voice.get_female_voice_catalog()
        self.assertFalse(catalog["provider_connected"])
        self.assertEqual(catalog["catalog_source"], "built_in")
        self.assertTrue(catalog["voices"])
        self.assertIn("sem acesso", catalog["warning"])


if __name__ == "__main__":
    unittest.main()
