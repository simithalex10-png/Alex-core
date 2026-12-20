"""UI contract checks for externally configured features."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UIContractTests(unittest.TestCase):
    def test_live_voice_catalog_uses_backend_camel_case_status(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("data.providerConnected", html)
        self.assertNotIn("data.provider_connected", html)

    def test_violet_visual_theme_is_loaded_from_current_stylesheet(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "alex-core-redesign.css").read_text(encoding="utf-8")
        self.assertIn("/alex-core-redesign.css?v=7", html)
        self.assertIn("--bg:#050409", css)
        self.assertIn("--violet:#bd5cff", css)
        self.assertIn(".frieren-dashboard .frieren-stage", css)
        self.assertIn("grid-template-columns:repeat(5,minmax(0,1fr))", css)

    def test_live_voice_explains_paid_tier_requirement_before_connecting(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("exige uma chave Gemini com acesso ao plano pago da API", html)

    def test_neural_voice_uses_server_audio_and_safari_playback_fallback(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("async function speak")
        end = html.index("function startVoiceListening", start)
        tts_flow = html[start:end]
        self.assertIn("/api/voice/synthesize", tts_flow)
        self.assertIn("audio.controls=true", tts_flow)
        self.assertIn("new Audio(frierenAudioUrl)", tts_flow)
        self.assertNotIn("speechSynthesis", html)
        self.assertNotIn("SpeechSynthesisUtterance", html)

    def test_live_voice_audio_is_muted_and_transcript_uses_neural_tts(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("audio.muted=true", html)
        self.assertIn("if(voiceOn)speak(entry.text)", html)

    def test_private_3d_editor_cleans_import_resources_after_success_or_failure(self):
        editor = (ROOT / "private-character-editor-app.html").read_text(encoding="utf-8")
        self.assertIn("finally{if(url)URL.revokeObjectURL(url)}", editor)
        self.assertIn("original.forEach(entry=>", editor)
        self.assertIn("material?.dispose?.()", editor)

    def test_scene_planner_does_not_require_a_saved_character(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("$('visionPipelinePlan').addEventListener")
        end = html.index("$('visionVideoGenerate').addEventListener", start)
        planner = html[start:end]
        self.assertNotIn("if(!characterId)", planner)
        self.assertIn("character_id:characterId||undefined", planner)

    def test_adult_and_creator_provider_selectors_reflect_configured_keys(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("syncPrivateProviderSelectors(data.providers||[])", html)
        self.assertIn("option.disabled=!configured.has(option.value)", html)

    def test_video_generation_is_disabled_until_vertex_credentials_exist(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("generateButton.disabled=!veo.configured", html)
        self.assertIn("$('visionVideoGenerate').disabled=true", html)
        self.assertIn("Configure as credenciais do Google Cloud e o bucket GCS", html)


if __name__ == "__main__":
    unittest.main()
