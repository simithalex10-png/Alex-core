import base64
import unittest
from unittest.mock import patch

import frieren_tts


class FrierenTtsTests(unittest.TestCase):
    def setUp(self):
        frieren_tts._VOICE_CACHE.clear()

    def test_default_payload_uses_supported_gemini_tts_generate_content(self):
        payload = frieren_tts.build_tts_payload("Olá, tudo bem?")
        self.assertEqual(payload["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(payload["contents"][0]["parts"][0]["speechMetadata"]["style"], frieren_tts.VOICE_STYLE)
        self.assertEqual(payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "Achernar")
        self.assertIn("Brazilian Portuguese", frieren_tts.VOICE_DESIGN_PROMPT)
        self.assertEqual(payload["contents"][0]["parts"][0]["text"], "Olá, tudo bem?")


    def test_custom_voice_id_is_passed_to_tts(self):
        payload = frieren_tts.build_tts_payload("Olá", "voice_abcdef123")
        self.assertEqual(payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "voice_abcdef123")

    def test_request_uses_project_scoped_gemini_platform_oauth_endpoint(self):
        with patch.dict("os.environ", {"GOOGLE_CLOUD_LOCATION": "global"}, clear=True):
            with patch.object(frieren_tts, "_google_access", return_value=("test-oauth-token", "alex-project")):
                with patch.object(frieren_tts, "_resolve_voice", return_value="voice_abcdef123"):
                    with patch.object(frieren_tts, "_request_json", return_value={"candidates": []}) as request:
                        frieren_tts._request("Teste")
        args = request.call_args
        self.assertEqual(
            args.args[0],
            "/projects/alex-project/locations/global/publishers/google/models/gemini-3.8-flash-tts:generateContent",
        )
        self.assertEqual(args.args[1], "test-oauth-token")
        self.assertEqual(args.kwargs["payload"]["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(args.kwargs["payload"]["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "voice_abcdef123")


    def test_custom_voice_provisioning_failure_falls_back_to_achernar(self):
        response = {"candidates": []}
        with patch.object(frieren_tts, "_google_access", return_value=("token", "project")), \\
             patch.object(frieren_tts, "_resolve_voice", side_effect=frieren_tts.SpeechSynthesisError("voice api unavailable")), \\
             patch.object(frieren_tts, "_request_json", return_value=response) as request:
            self.assertEqual(frieren_tts._request("Olá"), response)
        payload = request.call_args.kwargs["payload"]
        self.assertEqual(payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "Achernar")


    def test_empty_text_is_rejected(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.build_tts_payload("   ")

    def test_text_is_capped(self):
        payload = frieren_tts.build_tts_payload("a" * 5000)
        self.assertEqual(len(payload["contents"][0]["parts"][0]["text"]), 3500)

    def test_synthesize_extracts_pcm_audio_from_generate_content_response(self):
        pcm = bytes(480)
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000",
                           "data": base64.b64encode(pcm).decode("ascii")}
        }]}}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            audio = frieren_tts.synthesize("Teste de voz")
        self.assertTrue(audio.startswith(b"RIFF"))
        self.assertIn(b"WAVE", audio[:16])


    def test_synthesize_rejects_missing_audio(self):
        with patch.object(frieren_tts, "_request", return_value={"steps": []}):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste de voz")

    def test_synthesize_rejects_invalid_wav_header(self):
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/wav",
                           "data": base64.b64encode(b"not-a-wav").decode("ascii")}
        }]}}]}
        with patch.object(frieren_tts, "_request", return_value=response):
            with self.assertRaises(frieren_tts.SpeechSynthesisError):
                frieren_tts.synthesize("Teste de voz")


    def test_custom_voice_is_created_and_reused_through_project_voices_api(self):
        created = {"id": "voice_abcdef123"}
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(frieren_tts, "_voice_api_request", side_effect=[{"voices": []}, created]) as request:
                self.assertEqual(frieren_tts._resolve_voice("token", "project"), "voice_abcdef123")
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.kwargs["payload"]["store"], True)
        self.assertEqual(request.call_args.kwargs["payload"]["voice"]["languageCode"], "pt-BR")

    def test_custom_voice_resolver_caches_persistent_id_per_project(self):
        created = {"id": "voice_abcdef123"}
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(frieren_tts, "_voice_api_request", side_effect=[{"voices": []}, created]) as request:
                first = frieren_tts._resolve_voice("token", "project-cache")
                second = frieren_tts._resolve_voice("token", "project-cache")
        self.assertEqual(first, "voice_abcdef123")
        self.assertEqual(second, first)
        self.assertEqual(request.call_count, 2)

    def test_concurrent_voice_resolution_does_not_provision_duplicate_voices(self):
        from concurrent.futures import ThreadPoolExecutor
        created = {"id": "voice_abcdef123"}
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(frieren_tts, "_voice_api_request", side_effect=[{"voices": []}, created]) as request:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(
                        lambda _: frieren_tts._resolve_voice("token", "project-concurrent"),
                        range(2),
                    ))
        self.assertEqual(results, ["voice_abcdef123", "voice_abcdef123"])
        self.assertEqual(request.call_count, 2)

    def test_custom_voice_is_reused_without_creating_duplicate(self):
        existing = {"voices": [{"id": "voice_abcdef123", "displayName": frieren_tts.VOICE_DISPLAY_NAME}]}
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(frieren_tts, "_voice_api_request", return_value=existing) as request:
                self.assertEqual(frieren_tts._resolve_voice("token", "project"), "voice_abcdef123")
        request.assert_called_once()
        self.assertEqual(request.call_args.kwargs["query"], [("type", "prompted"), ("type", "replicated")])
        self.assertNotIn("payload", request.call_args.kwargs)

    def test_custom_voice_id_env_skips_voice_api(self):
        with patch.dict("os.environ", {"FRIEREN_TTS_VOICE_ID": "voice_abcdef123"}):
            with patch.object(frieren_tts, "_voice_api_request") as request:
                self.assertEqual(frieren_tts._resolve_voice("token", "project"), "voice_abcdef123")
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
