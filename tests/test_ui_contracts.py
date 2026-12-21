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

    def test_homepage_uses_primary_frieren_portrait_with_fallback(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "alex-core-redesign.css").read_text(encoding="utf-8")
        self.assertIn("/assets/frieren-hero.webp", html)
        self.assertIn("/assets/frieren-2d.jpg", html)
        self.assertIn("#avatarMount .frieren-2d-portrait", css)
        self.assertIn("object-fit:contain", css)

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

    def test_live_voice_routes_assistant_transcript_to_frieren_tts_and_keeps_live_audio_muted(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("async function startLiveVoiceMode")
        end = html.index("function stopVoiceMode", start)
        live_flow = html[start:end]
        self.assertLess(live_flow.index("audio.play().catch"), live_flow.index("await import("))
        self.assertIn("audio.muted=true", live_flow)
        self.assertIn("if(voiceOn)speak(entry.text)", html)
        start = html.index("async function speak(text)")
        end = html.index("function startVoiceListening", start)
        speech_flow = html[start:end]
        self.assertIn("audio.controls=true", speech_flow)
        self.assertIn("Toque em ▶ para reproduzir", speech_flow)

    def test_frieren_audio_playback_error_releases_resources_and_resumes_listening(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("async function speak(text)")
        end = html.index("function startVoiceListening", start)
        speech_flow = html[start:end]
        self.assertIn("if(frierenAudio===audio)frierenAudio=null", speech_flow)
        self.assertIn("URL.revokeObjectURL(frierenAudioUrl)", speech_flow)
        self.assertIn("if(voiceModeActive)startVoiceListening()", speech_flow)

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

    def test_navigation_targets_exist_and_are_reachable(self):
        import re
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        targets = set(re.findall(r'data-page=["\']([^"\']+)["\']', html))
        sections = set(re.findall(r'<section\b[^>]*\bid=["\']([^"\']+)["\']', html))
        self.assertTrue(targets)
        self.assertTrue(targets.issubset(sections))
        self.assertTrue({"chat", "companion", "characters", "vision", "admin"}.issubset(targets))

    def test_dom_ids_are_unique_and_enabled_id_buttons_have_a_handler_or_form(self):
        import re
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        scripts = "\n".join(match.group(1) for match in re.finditer(
            r'<script\\b[^>]*>([\\s\\S]*?)</script>', html, re.IGNORECASE
        ))
        tags = list(re.finditer(r'<button\\b([^>]*)>', html, re.IGNORECASE))
        ids = re.findall(r'<(?:section|div|button|form|input|select|textarea|video|span|p|img|nav|header|label)\\b[^>]*\\bid=["\']([^"\']+)["\'][^>]*>', html, re.IGNORECASE)
        self.assertEqual(len(ids), len(set(ids)), "DOM IDs must be unique")
        for tag in tags:
            attrs = tag.group(1)
            match = re.search(r'\\bid=["\']([^"\']+)["\']', attrs)
            if not match or re.search(r'\\bdisabled(?:\\s|$)', attrs):
                continue
            button_id = match.group(1)
            # Submit controls are wired through their containing form.
            if re.search(r'\\btype=["\']submit["\']', attrs):
                continue
            self.assertIn(button_id, scripts, f"Enabled button #{button_id} has no script reference")

    def test_disabled_controls_explain_their_prerequisites(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("Figurinos listados conforme a especificação", html)
        self.assertIn("Configure as credenciais do Google Cloud e o bucket GCS", html)


if __name__ == "__main__":
    unittest.main()
