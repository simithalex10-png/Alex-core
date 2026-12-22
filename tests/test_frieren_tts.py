import base64
import os
import unittest
from unittest.mock import patch

import frieren_tts


class FrierenTtsTests(unittest.TestCase):
    def setUp(self):
        self.cache = patch.object(frieren_tts, "_cached_voice_id", None)
        self.cache.start()

    def tearDown(self):
        self.cache.stop()

    def test_default_payload_uses_supported_generate_content_schema(self):
        payload = frieren_tts.build_tts_payload("Olá, tudo bem?")
        self.assertEqual(payload["contents"][0]["role"], "user")
        part = payload["contents"][0]["parts"][0]
        self.assertEqual(part["text"], "Olá, tudo bem?")
        self.assertEqual(part["speechMetadata"]["style"], frieren_tts.VOICE_STYLE)
        self.assertEqual(payload["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "Achernar")

    def test_custom_voice_id_is_passed_to_generate_content(self):
        payload = frieren_tts.build_tts_payload("Olá", "voice_abcdef123")
        self.assertEqual(payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "voice_abcdef123")

    def test_default_voice_does_not_probe_unsupported_voice_management_route(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": ""}, clear=False):
            with patch.object(frieren_tts, "_request_json") as request:
                self.assertEqual(frieren_tts._resolve_voice(), "Achernar")
        request.assert_not_called()

    def test_configured_custom_voice_is_used_without_voice_management_requests(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": "voice_abcdef123"}, clear=False):
            with patch.object(frieren_tts, "_request_json") as request:
                self.assertEqual(frieren_tts._resolve_voice(), "voice_abcdef123")
        request.assert_not_called()

    def test_invalid_configured_voice_falls_back_to_achernar(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": "not a voice id"}, clear=False):
            self.assertEqual(frieren_tts._resolve_voice(), "Achernar")

    def test_request_uses_generate_content_endpoint_and_wire_schema(self):
        response = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}}]}}]}
        with patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_resolve_voice", return_value="Achernar"), \
             patch.object(frieren_tts, "_request_json", return_value=response) as request:
            result = frieren_tts._request("Olá")
        self.assertEqual(result, response)
        self.assertEqual(request.call_args.args[0], "/models/gemini-3.8-flash-tts:generateContent")
        self.assertEqual(request.call_args.kwargs["method"], "POST")
        self.assertEqual(request.call_args.kwargs["payload"]["generationConfig"]["responseModalities"], ["AUDIO"])

    def test_stale_custom_voice_retries_once_with_achernar_and_caches_fallback(self):
        custom_error = frieren_tts.SpeechSynthesisError("Voz não encontrada.", 400, upstream_code=404)
        successful = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}}]}}]}
        with patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_stale123"), \
             patch.object(frieren_tts, "_request_json", side_effect=[custom_error, successful]) as request:
            result = frieren_tts._request("Olá")
        self.assertEqual(result, successful)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].kwargs["payload"]["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "voice_stale123")
        self.assertEqual(request.call_args_list[1].kwargs["payload"]["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "Achernar")
        self.assertEqual(frieren_tts._cached_voice_id, "Achernar")

    def test_non_voice_upstream_errors_are_not_retried(self):
        failure = frieren_tts.SpeechSynthesisError("Cota atingida.", 503, upstream_code=429)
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
        self.assertEqual(len(payload["contents"][0]["parts"][0]["text"]), 3500)

    def test_synthesize_extracts_wav_audio_from_generate_content(self):
        wav = b"RIFF" + b"1234" + b"WAVE" + b"test-audio"
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}
        }]}}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            self.assertEqual(frieren_tts.synthesize("Teste de voz"), wav)

    def test_synthesize_rejects_missing_audio(self):
        with patch.object(frieren_tts, "_request", return_value={"candidates": []}):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste de voz")

    def test_synthesize_rejects_invalid_wav_header(self):
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(b"not-a-wav").decode("ascii")}
        }]}}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste de voz")


if __name__ == "__main__":
    unittest.main()
