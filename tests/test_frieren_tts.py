import base64
import unittest
from unittest.mock import patch

import frieren_tts


class FrierenTtsTests(unittest.TestCase):
    def test_default_payload_uses_achernar_and_brazilian_portuguese(self):
        payload = frieren_tts.build_tts_payload("Olá, tudo bem?")
        config = payload["generationConfig"]
        self.assertEqual(config["responseModalities"], ["AUDIO"])
        self.assertEqual(config["speechConfig"]["languageCode"], "pt-BR")
        self.assertEqual(
            config["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
            "Achernar",
        )
        self.assertIn("calm", payload["contents"][0]["parts"][0]["speechMetadata"]["style"])

    def test_empty_text_is_rejected(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.build_tts_payload("   ")

    def test_text_is_capped(self):
        payload = frieren_tts.build_tts_payload("a" * 5000)
        self.assertEqual(len(payload["contents"][0]["parts"][0]["text"]), 3500)

    def test_synthesize_extracts_wav_audio(self):
        wav = b"RIFF" + b"test-audio"
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}
        }]}}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            self.assertEqual(frieren_tts.synthesize("Teste de voz"), wav)

    def test_synthesize_rejects_missing_audio(self):
        with patch.object(frieren_tts, "_request", return_value={"candidates": []}):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste de voz")


if __name__ == "__main__":
    unittest.main()
