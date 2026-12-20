import unittest
from unittest.mock import patch

import live_voice


class LiveVoiceTests(unittest.TestCase):
    def test_interaction_payload_is_private_and_uses_brazilian_audio(self):
        with patch.dict("os.environ", {"GEMINI_LIVE_MODEL": "gemini-live-duplex-1"}):
            payload = live_voice.build_interaction_payload("Aoede", "Tom mais descontraído")
        self.assertFalse(payload["store"])
        self.assertEqual(payload["model"], "gemini-live-duplex-1")
        self.assertEqual(payload["generation_config"]["thinking_level"], "low")
        self.assertEqual(payload["generation_config"]["speech_config"][0]["language"], "pt-BR")
        self.assertEqual(payload["generation_config"]["speech_config"][0]["voice"], "Aoede")
        self.assertIn("português brasileiro", payload["system_instruction"])
        self.assertIn("Tom mais descontraído", payload["system_instruction"])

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

    def test_core_catalog_contains_real_female_voice_options(self):
        ids = {item["id"] for item in live_voice.FEMALE_CORE_VOICES}
        self.assertIn("Aoede", ids)
        self.assertIn("Kore", ids)
        self.assertIn("Gacrux", ids)
        self.assertTrue(all(item["gender"] == "female" for item in live_voice.FEMALE_CORE_VOICES))


if __name__ == "__main__":
    unittest.main()
