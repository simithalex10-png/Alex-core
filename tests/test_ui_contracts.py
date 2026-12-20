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
        self.assertIn("▶ Tocar voz da Frieren", speech_flow)

    def test_frieren_audio_playback_error_releases_resources_and_resumes_listening(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("async function speak(text)")
        end = html.index("function startVoiceListening", start)
        speech_flow = html[start:end]
        self.assertIn("if(frierenAudio===audio)frierenAudio=null", speech_flow)
        self.assertIn("if(frierenAudioUrl===audioUrl){URL.revokeObjectURL(audioUrl);frierenAudioUrl=null}", speech_flow)
        error_flow = speech_flow[speech_flow.index("audio.onerror="):speech_flow.index("try{await audio.play()}")]
        self.assertIn("cleanup();audio.remove()", error_flow)
        self.assertIn("Tentar novamente", error_flow)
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


    def test_billable_frieren_tts_endpoint_requires_admin_session(self):
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        self.assertIn('if request_path not in ("/api/chat", "/api/live/session") and not self.require_access():', server)
        self.assertNotIn('if request_path not in ("/api/chat", "/api/live/session", "/api/voice/synthesize") and not self.require_access():', server)


    def test_autopilot_admin_status_displays_worker_count_and_heartbeat_freshness(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        store = (ROOT / "agent_store.py").read_text(encoding="utf-8")
        self.assertIn("workerData.worker_count", html)
        self.assertIn("último sinal:", html)
        self.assertIn("sinais expirados:", html)
        self.assertIn("list_worker_heartbeats(stale_after_seconds=45", server)
        self.assertIn("updated_at > NOW()", store)

    def test_google_oauth_transport_dependency_is_installed_for_render_tts(self):
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("google-auth[requests]>=2.40,<3.0", requirements)


    def test_frieren_tts_frontend_sends_admin_session_token(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("async function speak(text)")
        end = html.index("function startVoiceListening", start)
        flow = html[start:end]
        self.assertIn("'X-Alex-Session':accessPassword", flow)
        self.assertIn("if(!accessPassword||!adminAuth)", flow)


if __name__ == "__main__":
    unittest.main()
