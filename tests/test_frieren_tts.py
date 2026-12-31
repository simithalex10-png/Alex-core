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

    def test_default_payload_uses_gemini_interactions_v1beta_schema(self):
        payload = frieren_tts.build_tts_payload("Olá, tudo bem?")
        self.assertEqual(payload["model"], "gemini-3.8-flash-tts")
        self.assertEqual(payload["input"][0]["type"], "user_input")
        part = payload["input"][0]["content"][0]
        self.assertEqual(part["type"], "text")
        self.assertEqual(part["text"], "Olá, tudo bem?")
        self.assertEqual(part["annotations"][0]["type"], "speech_metadata")
        self.assertEqual(part["annotations"][0]["style"], frieren_tts.VOICE_STYLE)
        self.assertEqual(payload["response_format"]["mime_type"], "audio/wav")
        self.assertEqual(payload["generation_config"]["speech_config"][0]["voice"], "Achernar")

    def test_custom_voice_ids_are_supported(self):
        for voice in ("voice_abcdef123", "voicekey_abcdef123"):
            self.assertEqual(
                frieren_tts.build_tts_payload("Olá", voice)["generation_config"]["speech_config"][0]["voice"],
                voice,
            )

    def test_default_voice_and_configured_voice_resolution(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": ""}, clear=False):
            self.assertEqual(frieren_tts._resolve_voice(), "Achernar")
        with patch.object(frieren_tts, "_cached_voice_id", None):
            with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": "voice_abcdef123"}, clear=False):
                self.assertEqual(frieren_tts._resolve_voice(), "voice_abcdef123")

    def test_interactions_endpoint_uses_v1beta(self):
        self.assertEqual(frieren_tts._endpoint(), "https://generativelanguage.googleapis.com/v1beta/interactions")

    def test_missing_gemini_key_fails_with_actionable_message(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(frieren_tts.SpeechSynthesisError, "chave Gemini"):
                frieren_tts._api_key()

    def test_render_key_grmini_is_accepted_without_google_cloud_credentials(self):
        with patch.dict(os.environ, {"Key.grmini": "test-gemini-key"}, clear=True):
            self.assertEqual(frieren_tts._api_key(), "test-gemini-key")
            with patch.object(frieren_tts, "_request_json", return_value={"steps": []}) as request:
                with patch.object(frieren_tts, "_resolve_voice", return_value="Achernar"):
                    self.assertEqual(frieren_tts._request("Olá"), {"steps": []})
            request.assert_called_once()
            self.assertEqual(request.call_args.args[0], frieren_tts._endpoint())
            self.assertEqual(request.call_args.args[1], "test-gemini-key")
            self.assertEqual(request.call_args.kwargs["payload"]["model"], "gemini-3.8-flash-tts")

    def test_request_uses_gemini_api_key_and_interactions_payload(self):
        response = {"steps": [{"type": "model_output", "content": [{"type": "audio", "data": "UklGRg=="}]}]}
        with patch.object(frieren_tts, "_api_key", return_value="test-api-key"), \
             patch.object(frieren_tts, "_request_json", return_value=response) as request, \
             patch.object(frieren_tts, "_resolve_voice", return_value="Achernar"):
            self.assertEqual(frieren_tts._request("Olá"), response)
        self.assertEqual(request.call_args.args[0], "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(request.call_args.args[1], "test-api-key")
        self.assertEqual(request.call_args.kwargs["payload"]["response_format"]["type"], "audio")

    def test_custom_voice_falls_back_after_not_found(self):
        failure = frieren_tts.SpeechSynthesisError("not found", 400, upstream_code=404)
        success = {"steps": [{"type": "model_output", "content": [{"type": "audio", "data": "UklGRg=="}]}]}
        with patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_stale123"), \
             patch.object(frieren_tts, "_request_json", side_effect=[failure, success]) as request:
            self.assertEqual(frieren_tts._request("Olá"), success)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(
            request.call_args_list[1].kwargs["payload"]["generation_config"]["speech_config"][0]["voice"],
            "Achernar",
        )
        self.assertEqual(frieren_tts._cached_voice_id, "Achernar")

    def test_quota_errors_are_not_retried(self):
        failure = frieren_tts.SpeechSynthesisError("quota", 503, upstream_code=429)
        with patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_resolve_voice", return_value="voice_valid123"), \
             patch.object(frieren_tts, "_request_json", side_effect=failure) as request:
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts._request("Olá")
        request.assert_called_once()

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
        response = {"steps": []}
        with patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_request_json", return_value=response) as request:
            self.assertEqual(frieren_tts._request("Olá", voice="Aoede"), response)
        self.assertEqual(
            request.call_args.kwargs["payload"]["generation_config"]["speech_config"][0]["voice"],
            "Aoede",
        )

    def test_empty_text_is_rejected(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.build_tts_payload("   ")

    def test_text_is_capped(self):
        self.assertEqual(len(frieren_tts.build_tts_payload("a" * 5000)["input"][0]["content"][0]["text"]), 3500)

    def test_synthesize_extracts_rest_interactions_wav_audio(self):
        wav = b"RIFF" + b"1234" + b"WAVE" + b"test-audio"
        response = {
            "steps": [{
                "type": "model_output",
                "content": [{"type": "audio", "data": base64.b64encode(wav).decode("ascii")}],
            }]
        }
        with patch.object(frieren_tts, "_request", return_value=response) as request:
            self.assertEqual(frieren_tts.synthesize("Teste", voice="Aoede"), wav)
        request.assert_called_once_with("Teste", voice="Aoede")

    def test_synthesize_rejects_missing_audio(self):
        with patch.object(frieren_tts, "_request", return_value={"steps": []}):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste")

    def test_synthesize_rejects_invalid_wav_header(self):
        response = {
            "steps": [{
                "type": "model_output",
                "content": [{"type": "audio", "data": base64.b64encode(b"not-wav").decode("ascii")}],
            }]
        }
        with patch.object(frieren_tts, "_request", return_value=response):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste")


if __name__ == "__main__":
    unittest.main()
