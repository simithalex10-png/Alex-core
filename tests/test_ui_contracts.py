"""UI contract checks for externally configured features."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UIContractTests(unittest.TestCase):
    def test_frieren_neural_tts_is_the_only_default_speech_output(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("/api/voice/synthesize", html)
        self.assertIn("voiceOn=true", html)
        self.assertIn("voice:'Achernar'", html)
        self.assertIn("Gemini TTS", html)
        self.assertNotIn("speechSynthesis", html)
        self.assertNotIn("SpeechSynthesisUtterance", html)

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

    def test_live_voice_unlocks_audio_early_and_exposes_safari_playback_fallback(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("async function startLiveVoiceMode")
        end = html.index("function stopVoiceMode", start)
        voice_flow = html[start:end]
        self.assertLess(voice_flow.index("audio.play().catch"), voice_flow.index("await import("))
        self.assertIn("audio.muted=true", voice_flow)
        self.assertIn("audio.controls=true", voice_flow)
        self.assertIn("Safari bloqueou a reprodução automática", voice_flow)
        self.assertNotIn("try{await audio.play()}catch{}", voice_flow)

    def test_private_3d_editor_cleans_import_resources_after_success_or_failure(self):
        editor = (ROOT / "private-character-editor-app.html").read_text(encoding="utf-8")
        self.assertIn("finally{if(url)URL.revokeObjectURL(url)}", editor)
        self.assertIn("original.forEach(entry=>", editor)
        self.assertIn("material?.dispose?.()", editor)

    def test_video_generation_is_disabled_until_vertex_credentials_exist(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("generateButton.disabled=!veo.configured", html)
        self.assertIn("$('visionVideoGenerate').disabled=true", html)
        self.assertIn("Configure as credenciais do Google Cloud e o bucket GCS", html)


if __name__ == "__main__":
    unittest.main()
