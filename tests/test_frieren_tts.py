import base64
import unittest
from unittest.mock import patch

import frieren_tts


class FrierenTtsTests(unittest.TestCase):
    def test_default_payload_uses_gemini_38_and_frieren_fallback(self):
        payload = frieren_tts.build_tts_payload("Olá, tudo bem?")
        self.assertEqual(payload["model"], "gemini-3.8-flash-tts")
        self.assertEqual(payload["response_format"], {"type": "audio"})
        self.assertEqual(payload["generation_config"]["speech_config"], [{"voice": "Achernar"}])
        part = payload["input"][0]["content"][0]
        self.assertEqual(part["text"], "Olá, tudo bem?")
        self.assertEqual(part["annotations"][0]["type"], "speech_metadata")
        self.assertIn("Brazilian Portuguese", part["annotations"][0]["style"])

    def test_custom_voice_id_is_passed_to_tts(self):
        payload = frieren_tts.build_tts_payload("Olá", "voice_abcdef123")
        self.assertEqual(payload["generation_config"]["speech_config"], [{"voice": "voice_abcdef123"}])

    def test_voice_resolution_uses_explicit_custom_id_or_prebuilt_fallback(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(frieren_tts, "_cached_voice_id", None):
                self.assertEqual(frieren_tts._resolve_voice("test-key"), "Achernar")
        with patch.dict("os.environ", {"FRIEREN_TTS_VOICE_ID": "voice_abcdef123"}):
            self.assertEqual(frieren_tts._resolve_voice("test-key"), "voice_abcdef123")

    def test_voice_resolution_does_not_call_unavailable_developer_api_voice_route(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(frieren_tts, "_cached_voice_id", None):
                with patch.object(frieren_tts, "_request_json") as request:
                    self.assertEqual(frieren_tts._resolve_voice("test-key"), "Achernar")
        request.assert_not_called()

    def test_empty_text_is_rejected(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.build_tts_payload("   ")

    def test_text_is_capped(self):
        payload = frieren_tts.build_tts_payload("a" * 5000)
        self.assertEqual(len(payload["input"][0]["content"][0]["text"]), 3500)

    def test_synthesize_extracts_wav_audio_from_interaction_steps(self):
        wav = b"RIFF" + b"1234" + b"WAVE" + b"test-audio"
        response = {"steps": [{"type": "model_output", "content": [{
            "type": "audio", "mime_type": "audio/wav",
            "data": base64.b64encode(wav).decode("ascii"),
        }]}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            self.assertEqual(frieren_tts.synthesize("Teste de voz"), wav)

    def test_synthesize_rejects_missing_audio(self):
        with patch.object(frieren_tts, "_request", return_value={"steps": []}):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste de voz")

    def test_synthesize_rejects_invalid_wav_header(self):
        response = {"steps": [{"type": "model_output", "content": [{
            "type": "audio", "mime_type": "audio/wav",
            "data": base64.b64encode(b"not-a-wav").decode("ascii"),
        }]}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste de voz")


if __name__ == "__main__":
    unittest.main()
