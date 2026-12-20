import base64
import unittest

import frieren_tts


class FrierenTtsTests(unittest.TestCase):
    def test_generate_content_payload_uses_supported_tts_schema(self):
        payload = frieren_tts.build_tts_payload("Olá, tudo bem?", "voice_abcdef123")
        self.assertEqual(payload["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "voice_abcdef123")
        part = payload["contents"][0]["parts"][0]
        self.assertEqual(part["text"], "Olá, tudo bem?")
        self.assertIn("speechMetadata", part)
        self.assertNotIn("response_format", payload)
        self.assertNotIn("input", payload)

    def test_default_voice_is_achernar_when_custom_design_is_unavailable(self):
        payload = frieren_tts.build_tts_payload("Olá")
        self.assertEqual(payload["generationConfig"]["speechConfig"]["voiceConfig"]["voice"], "Achernar")

    def test_empty_text_is_rejected(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.build_tts_payload("   ")

    def test_text_is_capped(self):
        payload = frieren_tts.build_tts_payload("a" * 5000)
        self.assertEqual(len(payload["contents"][0]["parts"][0]["text"]), 3500)

    def test_voice_design_payload_omits_model(self):
        payload = {
            "store": True,
            "voice": {
                "type": "VOICE_TYPE_PROMPTED",
                "displayName": frieren_tts.VOICE_DISPLAY_NAME,
                "gender": "female",
                "languageCode": "pt-BR",
                "prompted": {"input": frieren_tts.VOICE_DESIGN_PROMPT},
            },
        }
        self.assertTrue(payload["store"])
        self.assertNotIn("model", payload["voice"])
        self.assertEqual(payload["voice"]["type"], "VOICE_TYPE_PROMPTED")

    def test_extract_audio_reads_generate_content_candidate(self):
        wav = b"RIFF" + b"1234" + b"WAVE" + b"test-audio"
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav).decode("ascii")}
        }]}}]}
        self.assertEqual(frieren_tts.extract_audio(response), wav)

    def test_extract_audio_converts_raw_l16_to_wav(self):
        pcm = b"\x00\x00" * 64
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/l16;rate=24000;channels=1", "data": base64.b64encode(pcm).decode("ascii")}
        }]}}]}
        audio = frieren_tts.extract_audio(response)
        self.assertTrue(audio.startswith(b"RIFF"))
        self.assertIn(b"WAVE", audio[:16])

    def test_extract_audio_rejects_missing_audio(self):
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.extract_audio({"candidates": []})

    def test_extract_audio_rejects_invalid_wav_header(self):
        response = {"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(b"not-a-wav").decode("ascii")}
        }]}}]}
        with self.assertRaises(frieren_tts.SpeechSynthesisError):
            frieren_tts.extract_audio(response)


if __name__ == "__main__":
    unittest.main()
