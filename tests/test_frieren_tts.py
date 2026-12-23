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

    def test_custom_voice_ids_are_supported(self):
        for voice in ("voice_abcdef123", "voicekey_abcdef123"):
            self.assertEqual(frieren_tts.build_tts_payload("Olá", voice)["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], voice)

    def test_default_voice_and_configured_voice_resolution(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": ""}, clear=False):
            self.assertEqual(frieren_tts._resolve_voice(), "Achernar")
        with patch.object(frieren_tts, "_cached_voice_id", None):
            with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": "voice_abcdef123"}, clear=False):
                self.assertEqual(frieren_tts._resolve_voice(), "voice_abcdef123")

    def test_global_vertex_endpoint_matches_documentation(self):
        self.assertEqual(frieren_tts._endpoint("alex-project", "global", "gemini-3.8-flash-tts"),
            "https://aiplatform.googleapis.com/v1/projects/alex-project/locations/global/publishers/google/models/gemini-3.8-flash-tts:generateContent")

    def test_regional_vertex_endpoint_uses_multiregional_host(self):
        self.assertEqual(frieren_tts._endpoint("alex-project", "us", "gemini-3.8-flash-tts"),
            "https://aiplatform.us.rep.googleapis.com/v1/projects/alex-project/locations/us/publishers/google/models/gemini-3.8-flash-tts:generateContent")

    def test_credentials_fail_clearly_when_cloud_identity_is_missing(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("google.auth.default", side_effect=RuntimeError("no ADC")):
                with self.assertRaisesRegex(frieren_tts.SpeechSynthesisError, "credenciais Google Cloud"):
                    frieren_tts._credentials()

    def test_request_uses_vertex_endpoint_and_bearer_token(self):
        response = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}}]}}]}
        with patch.object(frieren_tts, "_credentials", return_value=("test-token", "alex-project", "global")), \
             patch.object(frieren_tts, "_resolve_voice", return_value="Achernar"), \
             patch.object(frieren_tts, "_request_json", return_value=response) as request:
            self.assertEqual(frieren_tts._request("Olá"), response)
        self.assertEqual(request.call_args.args[0], "https://aiplatform.googleapis.com/v1/projects/alex-project/locations/global/publishers/google/models/gemini-3.8-flash-tts:generateContent")
        self.assertEqual(request.call_args.args[1], "test-token")
        self.assertEqual(request.call_args.kwargs["payload"]["generationConfig"]["responseModalities"], ["AUDIO"])

    def test_custom_voice_falls_back_after_not_found(self):
        failure = frieren_tts.SpeechSynthesisError("not found", 400, upstream_code=404)
        success = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}}]}}]}
        with patch.object(frieren_tts, "_credentials", return_value=("token", "project", "global")), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_stale123"), \
             patch.object(frieren_tts, "_request_json", side_effect=[failure, success]) as request:
            self.assertEqual(frieren_tts._request("Olá"), success)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[1].kwargs["payload"]["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "Achernar")
        self.assertEqual(frieren_tts._cached_voice_id, "Achernar")

    def test_quota_errors_are_not_retried(self):
        failure = frieren_tts.SpeechSynthesisError("quota", 503, upstream_code=429)
        with patch.object(frieren_tts, "_credentials", return_value=("token", "project", "global")), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_valid123"), \
             patch.object(frieren_tts, "_request_json", side_effect=failure) as request:
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts._request("Olá")
        request.assert_called_once()

    def test_custom_voice_requires_global_location(self):
        with patch.object(frieren_tts, "_credentials", return_value=("token", "project", "us")), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_abcdef123"):
            with self.assertRaisesRegex(frieren_tts.SpeechSynthesisError, "global"):
                frieren_tts._request("Olá")

    def test_voice_selection_accepts_prebuilt_voices_and_rejects_unknown_names(self):
        for voice in frieren_tts.SUPPORTED_PREBUILT_VOICES:
            self.assertEqual(frieren_tts.normalize_voice(voice), voice)
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.normalize_voice("untrusted-voice-name")

    def test_custom_voice_is_selectable_only_when_configured(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": "voice_custom123"}, clear=False):
            self.assertEqual(frieren_tts.normalize_voice("voice_custom123"), "voice_custom123")
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.normalize_voice("voice_other123")

    def test_request_uses_the_selected_prebuilt_voice(self):
        response = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": "UklGRg=="}}]}}]}
        with patch.object(frieren_tts, "_credentials", return_value=("test-token", "alex-project", "global")):
            with patch.object(frieren_tts, "_request_json", return_value=response) as request:
                self.assertEqual(frieren_tts._request("Olá", voice="Aoede"), response)
        self.assertEqual(request.call_args.kwargs["payload"]["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "Aoede")

    def test_empty_text_is_rejected(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.build_tts_payload("   ")

    def test_text_is_capped(self):
        self.assertEqual(len(frieren_tts.build_tts_payload("a" * 5000)["contents"][0]["parts"][0]["text"]), 3500)

    def test_synthesize_extracts_wav_audio(self):
        wav = b"RIFF" + b"1234" + b"WAVE" + b"test-audio"
        response = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}}]}}]}
        with patch.object(frieren_tts, "_request", return_value=response) as request:
            self.assertEqual(frieren_tts.synthesize("Teste", voice="Aoede"), wav)
        request.assert_called_once_with("Teste", voice="Aoede")

    def test_synthesize_rejects_missing_audio(self):
        with patch.object(frieren_tts, "_request", return_value={"candidates": []}):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste")

    def test_synthesize_rejects_invalid_wav_header(self):
        response = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(b"not-wav").decode("ascii")}}]}}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste")


if __name__ == "__main__":
    unittest.main()
