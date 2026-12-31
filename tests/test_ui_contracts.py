"""UI contract checks for externally configured features."""
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UIContractTests(unittest.TestCase):
    def test_frieren_action_route_is_registered_and_chat_handles_html_errors(self):
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('"/api/frieren/action", "/api/provider-test"', server)
        self.assertIn('if request_path not in ("/api/chat", "/api/voice/synthesize", "/api/frieren/action")', server)
        self.assertIn('"/api/live/session"', server)
        self.assertIn("fetch('/api/live/session',{method:'POST',headers:{'Content-Type':'application/json',...privateAuthHeaders()}", html)
        self.assertIn("function adminSessionReady()", html)
        self.assertIn("async function readApiJson(response,context='servidor',allowHttpError=false)", html)
        self.assertIn("Ação da Frieren", html)
        self.assertIn("Conversa com o ALEX CORE", html)
        self.assertIn("esperado JSON, recebido HTML", html)
        self.assertIn("function formatChatDisplay(answer,data,userText)", html)
        self.assertIn("[fonte:", html)
        self.assertIn("Citações:", html)
        self.assertIn("Sem fonte recuperada: não apresento procedimento oficial sem documento.", html)
        self.assertIn("pending.textContent=visibleAnswer", html)

    def test_autopilot_admin_status_displays_live_worker_heartbeats(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("workerData.worker_count", html)
        self.assertIn("heartbeat(s) ativo(s)", html)

    def test_frieren_neural_tts_is_primary_with_device_voice_fallback(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("/api/voice/synthesize", html)
        self.assertIn("voiceOn=true", html)
        self.assertIn("voice:$('liveVoiceSelect').value==='default'?'Achernar':$('liveVoiceSelect').value", html)
        self.assertIn("Gemini TTS", html)
        self.assertIn("Voz principal: Frieren · feminina", html)
        self.assertIn("id=\"liveVoiceSelect\" aria-label=\"Voz de saída da Frieren\"", html)
        self.assertIn("frieren_tts_voice", html)
        self.assertIn("body:JSON.stringify({text:spoken,voice:$('liveVoiceSelect').value==='default'?'':$('liveVoiceSelect').value})", html)
        self.assertIn("voz pt-BR do dispositivo continua disponível", html)
        self.assertIn("async function speakWithBrowser(text)", html)
        self.assertIn("new SpeechSynthesisUtterance(text)", html)
        self.assertIn("await speakWithBrowser(spoken)", html)
        self.assertIn('id="voiceStop"', html)
        self.assertIn("function stopFrierenSpeech()", html)
        self.assertIn("window.speechSynthesis?.cancel()", html)
        speech_flow = html[html.index("async function speak(text)"):html.index("function startVoiceListening")]
        self.assertIn("fetch('/api/voice/synthesize'", speech_flow)
        self.assertNotIn("speechSynthesis.speak", speech_flow)

    def test_homepage_uses_primary_frieren_portrait_with_fallback(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "alex-core-redesign.css").read_text(encoding="utf-8")
        self.assertIn("/assets/frieren-hero.webp", html)
        self.assertNotIn('<script type="module" src="/frieren3d-runtime.js">', html)
        self.assertNotIn("renderHistory();mountAvatar();", html)
        self.assertIn("/assets/frieren-2d.jpg", html)
        self.assertIn("#avatarMount .frieren-2d-portrait", css)
        self.assertIn("object-fit:contain", css)

    def test_current_visual_theme_is_loaded_from_current_stylesheet(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "alex-core-redesign.css").read_text(encoding="utf-8")
        self.assertIn("/alex-core-redesign.css?v=20", html)
        self.assertNotIn("dashboard-service-strip", html)
        self.assertIn('class="mobile-brand"', html)
        self.assertIn("ALEX CORE · Reference fidelity pass · navy / orange", css)
        self.assertIn("--violet:#ff7a1a", css)
        self.assertIn(".frieren-dashboard .frieren-stage", css)
        self.assertIn("grid-template-columns:repeat(5,minmax(0,1fr))", css)
        self.assertIn("ALEX CORE · official visual reference shell · dark default", css)
        self.assertIn("--ref-orange:#EE4D2D", css)
        self.assertIn('data-theme="dark"', html)
        self.assertIn('id="themeToggle"', html)
        self.assertIn('id="diagnostics"', html)
        self.assertIn("Diagnóstico em 10 passos", html)
        self.assertIn('id="diagnosticsSteps"', html)
        self.assertIn("/api/diagnostics", html)
        self.assertIn("Núcleo da aplicação", html)
        self.assertIn("Provedores de IA", html)
        self.assertNotIn("Este módulo ainda não tem fluxo, API ou dados operacionais.", html)
        self.assertIn('id="training"', html)
        self.assertIn('id="trainingList"', html)
        self.assertIn('id="trainingForm"', html)
        self.assertIn("Nenhum treinamento registrado", html)
        self.assertIn("Nada é preenchido automaticamente.", html)
        self.assertIn("/api/training", html)
        self.assertNotIn("Módulo ainda sem catálogo persistido.", html)
        self.assertIn('id="incidents"', html)
        self.assertIn('id="indicators"', html)
        self.assertIn('id="reports"', html)
        self.assertIn('id="sectors"', html)
        self.assertIn('data-page="sectors"', html)
        self.assertIn('id="knowledge"', html)
        self.assertIn('data-page="knowledge"', html)
        self.assertIn("Nenhum documento na base de conhecimento", html)
        self.assertIn("Esta lista não usa documentos de demonstração.", html)
        self.assertIn("/api/knowledge", html)
        self.assertIn("Integrações futuras", html)
        self.assertIn("Em breve", html)
        self.assertNotIn("1.846", html)
        self.assertNotIn("2.4M", html)
        self.assertNotIn("2,4M", html)
        self.assertIn("ALEX CORE · corporate orange consistency · light / dark", css)
        self.assertIn("--ac-primary:#EE4D2D", css)
        self.assertIn("--ac-accent:#FF6534", css)
        self.assertIn("--ac-soft:#FFF0EA", css)
        self.assertIn("--ac-bg:#F5F6F8", css)
        self.assertIn("--ac-dark-bg:#151922", css)
        self.assertIn('html[data-theme="dark"]', css)
        self.assertIn('id="themePreferenceToggle"', html)
        self.assertIn("function applyTheme(theme)", html)

    def test_incidents_module_uses_real_stored_data_or_clean_empty_state(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        self.assertIn('id="incidentsList"', html)
        self.assertIn('id="incidentsForm"', html)
        self.assertIn("adminRequest('/api/incidents?'+query.toString())", html)
        self.assertIn("Nenhuma ocorrência registrada", html)
        self.assertIn("Esta lista não usa dados de demonstração.", html)
        self.assertIn('"/api/incidents"', server)
        self.assertIn("CREATE TABLE IF NOT EXISTS alex_incidents", server)
        self.assertNotIn("Não há registro de ocorrências neste núcleo. A lista só aparecerá quando o backend passar a gravar esses eventos.", html)
        incidents = html[html.index('<section class="page" id="incidents"'):html.index('<section class="page" id="indicators"')]
        self.assertNotIn("EM BREVE", incidents)
        self.assertNotIn("coming-soon", incidents)
        self.assertNotIn("1.846", incidents)
        self.assertIn("[fonte:", html)
        self.assertIn("Sem fonte recuperada: não apresento procedimento oficial sem documento.", html)
        self.assertIn("/api/account/login", html)
        self.assertIn('data-theme="dark"', html)
        self.assertIn('id="mobileMenuToggle"', html)

    def test_live_voice_explains_paid_tier_requirement_before_connecting(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("exige uma chave Gemini com acesso ao plano pago da API", html)

    def test_live_voice_plays_native_audio_and_requests_portuguese_transcripts(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        live = (ROOT / "live_voice.py").read_text(encoding="utf-8")
        start = html.index("async function startLiveVoiceMode")
        end = html.index("function stopVoiceMode", start)
        live_flow = html[start:end]
        self.assertLess(live_flow.index("audio.play().catch"), live_flow.index("await import("))
        self.assertIn("audio.muted=!voiceOn", live_flow)
        self.assertIn("audio.volume=1", live_flow)
        self.assertNotIn("if(voiceOn)speak(entry.text)", html)
        self.assertIn('"input_audio_transcription"', live)
        self.assertIn('"output_audio_transcription"', live)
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
        self.assertIn("finally{createdUrls.forEach(url=>URL.revokeObjectURL(url))}", editor)
        self.assertIn("function disposeModelResources(model,savedEntries=[])", editor)
        self.assertIn("materials.forEach(material=>material.dispose?.())", editor)
        self.assertIn("textures.forEach(texture=>texture.dispose?.())", editor)
        self.assertIn("disposeModelResources(root,[...original.values()])", editor)

    def test_video_generation_is_disabled_until_vertex_credentials_exist(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("generateButton.disabled=!veo.configured", html)
        self.assertIn("$('visionVideoGenerate').disabled=true", html)
        self.assertIn("Configure as credenciais do Google Cloud e o bucket GCS", html)


    def test_autopilot_admin_discloses_github_write_credential_readiness(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        self.assertIn("workerData.github_write_enabled", html)
        self.assertIn("token de escrita ausente", html)
        self.assertIn("ALEX_AUTOPILOT_GITHUB_TOKEN", server)
        self.assertIn("workerData.muse_mcp_enabled", html)
        self.assertIn("workerData.gpu_worker_token_configured", html)
        self.assertIn("ALEX_GPU_WORKER_TOKEN", server)
        self.assertIn("ALEX_MUSE_MCP_TOKEN", server)
        self.assertIn("ALEX_MUSE_ALLOWED_ORIGINS", server)

    def test_character_studio_reports_gpu_worker_credential_readiness(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("adminRequest('/api/agents/worker')", html)
        self.assertIn("workerData.gpu_worker_token_configured", html)
        self.assertIn("ALEX_GPU_WORKER_TOKEN", html)
        self.assertIn("duration_seconds:requestedDuration", html)
        self.assertIn('<option value="8">8 segundos</option>', html[html.index('id="visionVideoDuration"'):html.index('id="visionVideoRatio"')])
        self.assertNotIn('<option value="8">8 segundos</option>', html[html.index('id="studioDuration"'):html.index('id="studioRatio"')])

    def test_professional_workspace_identity_retires_character_pages_without_deleting_data(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        tools = (ROOT / "agent_tools.py").read_text(encoding="utf-8")
        self.assertIn("id:'alex-core-default'", html)
        self.assertIn("activeCharacterId='alex-core-default'", html)
        self.assertIn("historyByCharacter['frieren-default']||history", html)
        self.assertIn("if(['companion','characters'].includes(id))id='chat';", html)
        self.assertIn('data.get("character_id") or "alex-core-default"', server)
        self.assertIn('query.get("character_id", ["alex-core-default"])', server)
        self.assertIn('args.get("character_id") or "alex-core-default"', tools)
        self.assertIn('id="companion"', html)
        self.assertIn('/assets/frieren-hero.webp', html)

    def test_mobile_navigation_has_five_primary_destinations_and_more_menu(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "alex-core-redesign.css").read_text(encoding="utf-8")
        self.assertIn('id="mobileMenuToggle"', html)
        self.assertIn('aria-label="Abrir menu"', html)
        self.assertIn('>Menu</button>', html)
        self.assertIn('button[data-page="projects"]{order:3}', css)
        self.assertIn('button[data-page="agents"]{order:4}', css)



    def test_memory_module_uses_the_professional_namespace(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("character_id:activeCharacterId||'alex-core-default',q:", html)
        self.assertIn("const payload={character_id:activeCharacterId||'alex-core-default',content:", html)
        self.assertNotIn("character_id:'frieren-default',q:", html)
        self.assertNotIn("const payload={character_id:'frieren-default',content:", html)

    def test_dashboard_uses_real_authenticated_data_sources(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        for marker in (
            "async function dashboardLoad(force=false)",
            "adminRequest('/api/conversations?character_id='+character)",
            "adminRequest('/api/projects')",
            "adminRequest('/api/memory?character_id='+character)",
            "adminRequest('/api/agents/tasks')",
            "adminRequest('/api/provider-telemetry?limit=50')",
            "adminRequest('/api/status')",
            "adminRequest('/api/agents/worker')",
            "adminRequest('/api/incidents')",
            "adminRequest('/api/training')",
            "adminRequest('/api/files')",
            "dashboardRenderConversations(conversations)",
            "dashboardRenderIncidents(openIncidents,requests[8].status!=='fulfilled')",
            "dashboardRenderTrainings(trainings,requests[9].status!=='fulfilled')",
            "dashboardRenderDocuments(documents,requests[10].status!=='fulfilled')",
            "dashboardRenderTasks(tasks)",
            "dashboardRenderModels(telemetry)",
            "dashboardSetService('database'",
            "if(!privateSessionReady())",
            "const adminReady=adminSessionReady()",
            "function adminSessionReady()",
            "async function diagnosticsLoad()",
            "fetch('/api/diagnostics'",
        ):
            self.assertIn(marker, html)
        for marker in ("dashboardKpiConversations", "dashboardKpiProjects", "dashboardKpiMemories",
                       "dashboardKpiOpenIncidents", "dashboardKpiTrainings", "dashboardKpiDocuments",
                       "dashboardKpiAgents", "dashboardKpiUsage", "dashboardServiceSummary",
                       "dashboardIncidentList", "dashboardTrainingList", "dashboardDocumentList"):
            self.assertIn('id="' + marker + '"', html)
        self.assertIn("Visão geral", html)
        self.assertIn("Nenhuma ocorrência aberta", html)
        self.assertIn("Nenhum treinamento registrado", html)
        self.assertIn("Nenhum documento registrado", html)
        self.assertIn("Esta lista não usa dados de demonstração.", html)
        self.assertNotIn("1,247", html)
        self.assertNotIn("98.2%", html)
        self.assertNotIn("1.846", html)
        self.assertNotIn("2.4M", html)

    def test_character_sync_keeps_legacy_data_but_does_not_restore_frieren_as_default(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("remoteCharacters.filter(x=>x.id!=='frieren-default')", html)
        self.assertIn("legacyCharacters.filter(item=>!characters.some(character=>character.id===item.id))", html)
        self.assertIn("activeCharacterId='alex-core-default'", html)
        self.assertIn("activeCharacterId='alex-core-default';", html)



    def test_reference_topbar_search_notifications_and_profile_are_functional(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        for marker in (
            'id="globalSearchForm"',
            'id="globalSearch"',
            'id="notificationsButton"',
            'id="notificationsPanel"',
            'id="adminEntry"',
            "async function globalSearchRun(query)",
            "adminRequest('/api/files?q='+encoded)",
            "adminRequest('/api/agenda?q='+encoded)",
            "adminRequest('/api/training?q='+encoded)",
            "renderNotifications()",
            "Ctrl K",
        ):
            self.assertIn(marker, html)
        self.assertIn("dashboard:'Olá, Alex! 👋'", html)
        self.assertIn('id="memoryNotes"', html)
        self.assertIn("$('memoryNotes').value=memory", html)
        self.assertIn("memory=$('memoryNotes')?$('memoryNotes').value:''", html)
        self.assertNotIn("$('memory').value=memory", html)
        self.assertIn('id="toolsRefreshStatus"', html)
        self.assertIn('id="sidebarUserMore"', html)
        self.assertIn('alex-mobile-functional-fixes', html)



    def test_admin_database_backup_ui_is_authenticated_and_verified(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "alex-core-redesign.css").read_text(encoding="utf-8")
        self.assertIn('id="downloadDatabaseBackup"', html)
        self.assertIn('id="databaseBackupStatus"', html)
        self.assertIn("fetch('/api/admin/database/backup'", html)
        self.assertIn("'X-Alex-Session':accessPassword", html)
        self.assertIn("X-Backup-Verified", html)
        self.assertIn("X-Backup-SHA256", html)
        self.assertIn("legacy-frieren-admin", html)
        self.assertIn(".legacy-frieren-admin{display:none!important}", css)
        self.assertNotIn("Frieren Administrador", html)

    def test_indicators_and_reports_use_real_sources_and_empty_states(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        server = (ROOT / "servidor.py").read_text(encoding="utf-8")
        self.assertIn('"/api/indicators"', server)
        self.assertIn('"/api/reports"', server)
        self.assertIn("adminRequest('/api/indicators')", html)
        self.assertIn("adminRequest('/api/reports')", html)
        self.assertIn('id="indicatorConversations"', html)
        self.assertIn('id="reportsList"', html)
        self.assertIn("function metricDisplay(metric,formatter)", html)
        self.assertIn("return '—'", html)
        indicators = html[html.index('<section class="page" id="indicators"'):html.index('<section class="page" id="reports"')]
        reports = html[html.index('<section class="page" id="reports"'):html.index('<section class="page" id="sectors"')]
        self.assertNotIn("EM BREVE", indicators)
        self.assertNotIn("EM BREVE", reports)
        self.assertNotIn("Os indicadores de negócio ainda não têm fonte própria", html)
        self.assertIn("Diagnóstico em 10 passos", html)
        self.assertIn("/api/diagnostics", html)
        self.assertNotIn("1.846", html)
        self.assertNotIn("2.4M", html)
        self.assertIn("[fonte:", html)
        self.assertIn("/api/account/login", html)
        self.assertIn('data-theme="dark"', html)



if __name__ == "__main__":
    unittest.main()
