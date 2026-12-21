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

    def test_voice_design_payload_omits_model_for_stored_prompted_voice(self):
        with patch.object(frieren_tts, "_api_key", return_value="test-key"):
            with patch.object(frieren_tts, "_cached_voice_id", None):
                with patch.object(frieren_tts, "_voice_lock"):
                    with patch.object(frieren_tts, "_request_json", return_value={"id": "voice_abcdef123"}) as request:
                        frieren_tts._resolve_voice("test-key")
        payload = request.call_args.kwargs["payload"]
        self.assertTrue(payload["store"])
        self.assertEqual(payload["voice"]["type"], "prompted")
        self.assertNotIn("model", payload["voice"])
        self.assertIn("prompted", payload["voice"])

    def test_stale_custom_voice_retries_once_with_achernar(self):
        custom_error = frieren_tts.SpeechSynthesisError(
            "Voz não encontrada.", 400, upstream_code=404
        )
        successful = {"output_audio": {"data": "UklGRg==", "mime_type": "audio/wav"}}
        with patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_stale123"), \
             patch.object(frieren_tts, "_request_json", side_effect=[custom_error, successful]) as request:
            result = frieren_tts._request("Olá")
        self.assertEqual(result, successful)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(
            request.call_args_list[0].kwargs["payload"]["generation_config"]["speech_config"],
            [{"voice": "voice_stale123"}],
        )
        self.assertEqual(
            request.call_args_list[1].kwargs["payload"]["generation_config"]["speech_config"],
            [{"voice": "Achernar"}],
        )

    def test_non_voice_upstream_errors_are_not_retried(self):
        failure = frieren_tts.SpeechSynthesisError(
            "Cota atingida.", 503, upstream_code=429
        )
        with patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_valid123"), \
             patch.object(frieren_tts, "_request_json", side_effect=failure) as request:
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts._request("Olá")
        request.assert_called_once()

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
