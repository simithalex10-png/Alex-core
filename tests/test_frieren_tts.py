import base64
import os
import struct
import unittest
from unittest.mock import patch

import frieren_tts


class FrierenTtsTests(unittest.TestCase):
    def setUp(self):
        self.cache = patch.object(frieren_tts, "_cached_voice_id", None)
        self.cache.start()

    def tearDown(self):
        self.cache.stop()

    def test_default_payload_uses_vertex_generate_content_schema(self):
        payload = frieren_tts.build_tts_payload("Olá, tudo bem?")
        self.assertEqual(payload["contents"][0]["role"], "user")
        part = payload["contents"][0]["parts"][0]
        self.assertEqual(part["text"], "Olá, tudo bem?")
        self.assertEqual(part["speechMetadata"]["style"], frieren_tts.VOICE_STYLE)
        self.assertEqual(payload["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(
            payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"],
            "Achernar",
        )

    def test_vertex_endpoint_uses_google_publisher_generate_content(self):
        self.assertEqual(
            frieren_tts._vertex_endpoint("alex-core-prod", "global", "gemini-3.8-flash-tts"),
            "https://aiplatform.googleapis.com/v1/projects/alex-core-prod/locations/global/publishers/google/models/gemini-3.8-flash-tts:generateContent",
        )
        self.assertEqual(
            frieren_tts._vertex_endpoint("alex-core-prod", "us", "gemini-3.8-flash-tts"),
            "https://aiplatform.us.rep.googleapis.com/v1/projects/alex-core-prod/locations/us/publishers/google/models/gemini-3.8-flash-tts:generateContent",
        )

    def test_gemini_api_fallback_uses_2_5_prebuilt_voice_schema(self):
        payload = frieren_tts.build_fallback_tts_payload("Olá.", "Aoede")
        self.assertEqual(payload["contents"][0]["parts"][0]["text"], "Olá.")
        self.assertEqual(payload["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(
            payload["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
            "Aoede",
        )
        self.assertEqual(
            frieren_tts._gemini_api_endpoint(),
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent",
        )

    def test_custom_voice_uses_prebuilt_voice_for_2_5_fallback(self):
        payload = frieren_tts.build_fallback_tts_payload("Olá.", "voice_custom123")
        self.assertEqual(
            payload["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
            "Achernar",
        )

    def test_vertex_is_primary_when_oauth_credentials_are_available(self):
        response = {"candidates": []}
        with patch.object(frieren_tts, "_credentials", return_value=("oauth-token", "alex-core-prod", "global")), \
             patch.object(frieren_tts, "_request_vertex_json", return_value=response) as request, \
             patch.object(frieren_tts, "_request_gemini_json") as fallback:
            self.assertEqual(frieren_tts._request("Olá", voice="Achernar"), response)
        request.assert_called_once()
        self.assertEqual(
            request.call_args.args[0],
            "https://aiplatform.googleapis.com/v1/projects/alex-core-prod/locations/global/publishers/google/models/gemini-3.8-flash-tts:generateContent",
        )
        self.assertEqual(request.call_args.args[1], "oauth-token")
        self.assertEqual(request.call_args.kwargs["timeout"], 25)
        self.assertEqual(request.call_args.kwargs["payload"]["generationConfig"]["responseModalities"], ["AUDIO"])
        fallback.assert_not_called()

    def test_vertex_auth_short_circuits_when_render_has_no_google_cloud_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(frieren_tts.SpeechSynthesisError, "GOOGLE_CLOUD_PROJECT"):
                frieren_tts._credentials()

    def test_missing_vertex_credentials_falls_back_to_gemini_api_key(self):
        response = {"candidates": []}
        with patch.object(
            frieren_tts, "_credentials",
            side_effect=frieren_tts.SpeechSynthesisError("Vertex OAuth missing", 503),
        ), patch.object(frieren_tts, "_api_key", return_value="test-gemini-key"), \
             patch.object(frieren_tts, "_request_gemini_json", return_value=response) as request:
            result = frieren_tts._request("Olá", voice="Aoede")
        self.assertEqual(result["_alex_tts_provider"], "gemini-api-fallback")
        self.assertEqual(request.call_args.args[0], frieren_tts._gemini_api_endpoint())
        self.assertEqual(request.call_args.args[1], "test-gemini-key")
        self.assertEqual(
            request.call_args.kwargs["payload"]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"],
            "Aoede",
        )

    def test_vertex_forbidden_falls_back_to_gemini_api(self):
        response = {"candidates": []}
        failure = frieren_tts.SpeechSynthesisError("Vertex forbidden", 503, upstream_code=403)
        with patch.object(frieren_tts, "_credentials", return_value=("oauth-token", "alex-core-prod", "global")), \
             patch.object(frieren_tts, "_request_vertex_json", side_effect=failure), \
             patch.object(frieren_tts, "_api_key", return_value="test-key"), \
             patch.object(frieren_tts, "_request_gemini_json", return_value=response) as fallback:
            result = frieren_tts._request("Olá")
        self.assertEqual(result["_alex_tts_provider"], "gemini-api-fallback")
        fallback.assert_called_once()

    def test_both_provider_failures_return_actionable_error(self):
        with patch.object(
            frieren_tts, "_credentials",
            side_effect=frieren_tts.SpeechSynthesisError("Vertex credentials missing", 503),
        ), patch.object(
            frieren_tts, "_api_key",
            side_effect=frieren_tts.SpeechSynthesisError("Gemini key missing", 503),
        ):
            with self.assertRaisesRegex(frieren_tts.SpeechSynthesisError, "Gemini 3.8.*Gemini 2.5"):
                frieren_tts._request("Olá")

    def test_render_legacy_gemini_key_is_accepted_for_fallback(self):
        with patch.dict(os.environ, {"Key.grmini": "legacy-gemini-key"}, clear=True):
            self.assertEqual(frieren_tts._api_key(), "legacy-gemini-key")

    def test_missing_gemini_api_key_has_actionable_message(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(frieren_tts.SpeechSynthesisError, "chave Gemini"):
                frieren_tts._api_key()

    def test_model_environment_overrides_are_validated(self):
        with patch.dict(os.environ, {"GEMINI_TTS_MODEL": "gemini-3.8-flash-tts", "GEMINI_TTS_FALLBACK_MODEL": "gemini-2.5-flash-preview-tts"}, clear=False):
            self.assertEqual(frieren_tts._model_name(), "gemini-3.8-flash-tts")
            self.assertEqual(frieren_tts._fallback_model_name(), "gemini-2.5-flash-preview-tts")
        with patch.dict(os.environ, {"GEMINI_TTS_MODEL": "bad model"}, clear=False):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts._model_name()

    def test_voice_selection_accepts_prebuilt_voices_and_rejects_unknown_names(self):
        for voice in frieren_tts.SUPPORTED_PREBUILT_VOICES:
            self.assertEqual(frieren_tts.normalize_prebuilt_voice(voice), voice)
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.normalize_prebuilt_voice("untrusted-voice-name")

    def test_custom_voice_is_selectable_only_when_configured(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": "voice_custom123"}, clear=False):
            self.assertEqual(frieren_tts.normalize_voice("voice_custom123"), "voice_custom123")
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.normalize_voice("voice_other123")

    def test_default_voice_and_configured_voice_resolution(self):
        with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": ""}, clear=False):
            self.assertEqual(frieren_tts._resolve_voice(), "Achernar")
        with patch.object(frieren_tts, "_cached_voice_id", None):
            with patch.dict(os.environ, {"FRIEREN_TTS_VOICE_ID": "voice_custom123"}, clear=False):
                self.assertEqual(frieren_tts._resolve_voice(), "voice_custom123")

    def test_voice_design_payload_remains_a_separate_explicit_operation(self):
        payload = frieren_tts.build_voice_design_payload()
        self.assertEqual(payload["voice"]["type"], "VOICE_TYPE_PROMPTED")
        self.assertTrue(payload["store"])
        self.assertEqual(payload["voice"]["languageCode"], "pt-BR")

    def test_synthesize_extracts_vertex_wav_audio(self):
        wav = b"RIFF" + b"1234" + b"WAVE" + b"test-audio"
        response = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "inlineData": {
                            "mimeType": "audio/wav",
                            "data": base64.b64encode(wav).decode("ascii"),
                        }
                    }]
                }
            }]
        }
        with patch.object(frieren_tts, "_request", return_value=response):
            self.assertEqual(frieren_tts.synthesize("Teste"), wav)

    def test_synthesize_wraps_gemini_2_5_pcm_in_wav_header(self):
        pcm = struct.pack("<hhhh", 0, 1000, -1000, 0)
        response = {
            "_alex_tts_provider": "gemini-api-fallback",
            "candidates": [{
                "content": {
                    "parts": [{
                        "inlineData": {
                            "mimeType": "audio/L16;rate=24000",
                            "data": base64.b64encode(pcm).decode("ascii"),
                        }
                    }]
                }
            }]
        }
        with patch.object(frieren_tts, "_request", return_value=response):
            wav = frieren_tts.synthesize("Teste")
        self.assertEqual(wav[:4], b"RIFF")
        self.assertEqual(wav[8:12], b"WAVE")
        self.assertEqual(struct.unpack("<I", wav[24:28])[0], 24000)
        self.assertEqual(wav[-len(pcm):], pcm)

    def test_synthesize_rejects_missing_audio(self):
        with patch.object(frieren_tts, "_request", return_value={"candidates": []}):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste")

    def test_synthesize_rejects_invalid_wav_header(self):
        response = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "inlineData": {
                            "mimeType": "audio/wav",
                            "data": base64.b64encode(b"not-wav").decode("ascii"),
                        }
                    }]
                }
            }]
        }
        with patch.object(frieren_tts, "_request", return_value=response):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste")

    def test_empty_text_is_rejected(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.build_tts_payload("   ")

    def test_text_is_capped(self):
        text = frieren_tts.build_tts_payload("a" * 5000)["contents"][0]["parts"][0]["text"]
        self.assertEqual(len(text), 3500)


if __name__ == "__main__":
    unittest.main()
