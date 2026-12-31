import json
import base64
import hashlib
import io
import os
import tempfile
import zipfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import servidor
import frieren_tts


class CoreApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.env = patch.dict(os.environ, {
            # Keep tests isolated from production's Argon2id hash and signing secret.
            "ALEX_ACCESS_PASSWORD_HASH": servidor._ADMIN_PASSWORD_HASHER.hash("test-admin-password"),
            "ALEX_SESSION_SIGNING_KEY": "ci-test-session-signing-key-0123456789",
            "ALEX_ACCESS_PASSWORD": "",
            "GEMINI_API_KEY": "test-key",
            "GEMINI_MODEL": "gemini-test-model",
            "DATABASE_URL": "",
        }, clear=False)
        self.env.start()
        with servidor.CHAT_RATE_LOCK:
            servidor.CHAT_RATE_BUCKETS.clear()

    def tearDown(self):
        self.env.stop()

    def request(self, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request_headers = {"Content-Type": "application/json", **(headers or {})}
        if "X-Alex-Password" in request_headers and path.split("?", 1)[0] != "/api/status":
            password = request_headers.pop("X-Alex-Password")
            request_headers["X-Alex-Session"] = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        req = urllib.request.Request(
            self.base + path,
            data=data,
            headers=request_headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_visual_storage_schema_is_initialized_on_startup(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}, clear=False), patch(
            "servidor.character_core.ensure_schema"
        ) as character_schema, patch("servidor.creative_assets.ensure_schema") as assets_schema, patch(
            "servidor.visual_memory.ensure_schema"
        ) as memory_schema, patch("servidor.video_engine.ensure_schema") as video_schema:
            self.assertTrue(servidor.initialize_creative_storage())
        character_schema.assert_called_once()
        assets_schema.assert_called_once()
        memory_schema.assert_called_once()
        video_schema.assert_called_once()

    def test_visual_storage_schema_skips_when_database_is_unconfigured(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False), patch(
            "servidor.character_core.ensure_schema"
        ) as character_schema, patch("servidor.creative_assets.ensure_schema") as assets_schema:
            self.assertFalse(servidor.initialize_creative_storage())
        character_schema.assert_not_called()
        assets_schema.assert_not_called()

    def test_health_is_available(self):
        status, body = self.request("/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")

    def test_live_voice_route_exposes_frontend_contract(self):
        catalog = {
            "voices": [{"id": "Aoede", "name": "Aoede"}],
            "provider_connected": True,
            "catalog_source": "api",
            "warning": None,
        }
        with patch("live_voice.get_female_voice_catalog", return_value=catalog):
            status, body = self.request("/api/live/voices")
        self.assertEqual(status, 200)
        self.assertTrue(body["providerConnected"])
        self.assertEqual(body["catalogSource"], "api")
        self.assertNotIn("provider_connected", body)

    def test_live_voice_session_is_rate_limited_before_provider_call(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        with patch.object(servidor.Handler, "allow_chat_request", return_value=False), patch(
            "live_voice.create_live_session"
        ) as create_session:
            status, body = self.request(
                "/api/live/session", {"voice": "Aoede"}, {"X-Alex-Session": token})
        self.assertEqual(status, 429)
        self.assertIn("error", body)
        create_session.assert_not_called()

    def test_static_assets_expose_etag_and_return_304_when_unchanged(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as response:
            etag = response.headers.get("ETag")
            body = response.read()
            self.assertEqual(response.status, 200)
            self.assertTrue(etag)
            self.assertEqual(response.headers.get("Cache-Control"), "no-cache")
            self.assertGreater(len(body), 1000)
        request = urllib.request.Request(self.base + "/", headers={"If-None-Match": etag})
        with self.assertRaises(urllib.error.HTTPError) as cached:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(cached.exception.code, 304)
        self.assertEqual(cached.exception.headers.get("ETag"), etag)
        self.assertEqual(cached.exception.read(), b"")
        head = urllib.request.Request(self.base + "/alex-core-redesign.css?v=15", method="HEAD")
        with urllib.request.urlopen(head, timeout=5) as response:
            css_etag = response.headers.get("ETag")
            self.assertEqual(response.status, 200)
            self.assertTrue(css_etag)
            self.assertEqual(response.read(), b"")
        cached_head = urllib.request.Request(
            self.base + "/alex-core-redesign.css?v=15",
            method="HEAD",
            headers={"If-None-Match": css_etag},
        )
        with self.assertRaises(urllib.error.HTTPError) as cached:
            urllib.request.urlopen(cached_head, timeout=5)
        self.assertEqual(cached.exception.code, 304)
        self.assertEqual(cached.exception.read(), b"")

    def test_css_javascript_and_frieren_image_assets_are_served(self):
        for path, expected_type in (
            ("/alex-core-redesign.css?v=6", "text/css"),
            ("/frieren3d-runtime.js", "application/javascript"),
            ("/assets/frieren-hero.webp", "image/webp"),
            ("/assets/frieren-2d.jpg", "image/jpeg"),
        ):
            with urllib.request.urlopen(self.base + path, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(response.headers.get("Content-Type", "").startswith(expected_type))

    def test_static_page_csp_allows_only_the_trusted_sketchfab_embed_origin(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as response:
            policy = response.headers.get("Content-Security-Policy", "")
            self.assertIn("frame-src https://sketchfab.com", policy)
            self.assertIn("frame-ancestors 'none'", policy)
            self.assertNotIn("frame-src https:", policy.replace("frame-src https://sketchfab.com", ""))
    def test_static_asset_resolver_rejects_source_files_and_path_traversal(self):
        self.assertIsNone(servidor.resolve_static_asset("/servidor.py"))
        self.assertIsNone(servidor.resolve_static_asset("/../servidor.py"))
        self.assertIsNone(servidor.resolve_static_asset("/%2e%2e/servidor.py"))

    def test_admin_session_token_is_signed_and_expires(self):
        token = servidor.create_admin_session_token("secret", issued_at=1000)
        self.assertTrue(servidor.validate_admin_session_token(token, "secret", now=2000, ttl_seconds=28800))
        self.assertFalse(servidor.validate_admin_session_token(token, "wrong", now=2000, ttl_seconds=28800))
        self.assertFalse(servidor.validate_admin_session_token(token, "secret", now=30000, ttl_seconds=28800))

    def test_status_bootstrap_issues_expiring_admin_session(self):
        with patch("servidor.ollama_request", side_effect=RuntimeError("offline")):
            status, body = self.request("/api/status", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertTrue(servidor.validate_admin_session_token(body["session_token"], servidor.admin_session_signing_secret()))
        self.assertEqual(body["session_expires_in"], 28800)

    def test_private_editor_html_requires_server_validated_admin_session(self):
        request = urllib.request.Request(self.base + "/api/private-character-editor")
        with self.assertRaises(urllib.error.HTTPError) as denied:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(denied.exception.code, 401)
        self.assertIn("Acesso protegido", denied.exception.read().decode("utf-8"))
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        request = urllib.request.Request(
            self.base + "/api/private-character-editor",
            headers={"X-Alex-Session": token, "Accept": "text/html"},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertTrue(response.headers.get("Cache-Control", "").startswith("no-store"))
            self.assertIn("Editor 3D de personagem", body)
            self.assertIn("Palco 3D", body)
            self.assertIn("Salvar conjunto", body)
            self.assertIn("Aplicar conjunto", body)
            self.assertIn("Mostrar categoria", body)
            self.assertIn("Ocultar categoria", body)
            self.assertIn("modelSignature()", body)

    def test_private_editor_app_cannot_be_fetched_as_public_static_asset(self):
        self.assertIsNone(servidor.resolve_static_asset("/private-character-editor-app.html"))
        self.assertIsNone(servidor.resolve_static_asset("/%70rivate-character-editor-app.html"))

    def test_provider_telemetry_requires_admin_authentication(self):
        status, body = self.request("/api/provider-telemetry")
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_provider_telemetry_returns_limited_operational_metadata(self):
        rows = [{
            "id": 7, "provider": "gemini", "model": "gemini-3.5-flash-lite",
            "occurred_at": "2026-12-19T20:00:00Z", "duration_ms": 820,
            "result": "error", "http_status": 404, "input_tokens": None,
            "output_tokens": None, "error_category": "model_unavailable",
        }]
        with patch("servidor.list_provider_telemetry", return_value=rows) as query:
            status, body = self.request(
                "/api/provider-telemetry?limit=10",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["items"][0]["provider"], "gemini")
        self.assertNotIn("prompt", json.dumps(body).lower())
        self.assertNotIn("key", json.dumps(body).lower())
        query.assert_called_once_with(10)

    def test_agent_worker_status_requires_admin_authentication(self):
        import agent_worker
        status, _ = self.request("/api/agents/worker")
        self.assertEqual(status, 401)
        agent_worker.RUNNING.set()
        try:
            with patch.dict("os.environ", {"ALEX_AUTOPILOT_GITHUB_TOKEN": "", "ALEX_MUSE_MCP_TOKEN": "", "ALEX_MUSE_ALLOWED_ORIGINS": "", "ALEX_GPU_WORKER_TOKEN": ""}):
                with patch("servidor.agent_store.list_worker_heartbeats", return_value=[]):
                    status, body = self.request(
                        "/api/agents/worker",
                        headers={"X-Alex-Password": "test-admin-password"},
                    )
            self.assertEqual(status, 200)
            self.assertTrue(body["running"])
            self.assertEqual(body["worker_count"], 0)
            self.assertEqual(body["queue"], "postgresql")
            self.assertTrue(body["github_read_enabled"])
            self.assertFalse(body["github_write_enabled"])
            self.assertFalse(body["muse_mcp_enabled"])
            self.assertFalse(body["muse_origin_allowlist_configured"])
            self.assertFalse(body["gpu_worker_token_configured"])
        finally:
            agent_worker.RUNNING.clear()

    def test_agent_message_and_memory_routes_require_admin_authentication(self):
        for path in ("/api/agents/messages", "/api/agents/memory"):
            status, _ = self.request(path)
            self.assertEqual(status, 401)

    def test_worker_pause_and_resume_control_requires_admin_authentication(self):
        import agent_worker
        status, _ = self.request("/api/agents/control", {"action": "pause"})
        self.assertEqual(status, 401)
        status, body = self.request(
            "/api/agents/control", {"action": "pause"},
            {"X-Alex-Password": "test-admin-password"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(body["paused"])
        status, body = self.request(
            "/api/agents/control", {"action": "resume"},
            {"X-Alex-Password": "test-admin-password"},
        )
        self.assertEqual(status, 200)
        self.assertFalse(body["paused"])
        self.assertFalse(agent_worker.STOP.is_set())

    def test_admin_creator_chat_requires_admin_authentication(self):
        status, body = self.request("/api/admin/chat", {"message":"Olá"})
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_admin_creator_chat_uses_separate_creator_context_and_persists(self):
        with patch("servidor.remote_chat", return_value=("Resposta privada","gemini-test-model")) as mocked, patch("servidor.save_private_conversation") as save, patch("servidor.agent_store.get_agent_profile") as profile, patch("servidor.agent_store.list_agent_memory") as memory, patch("servidor.db_list_memories", return_value=[{"category":"preferencias","content":"Projeto privado: manter foco no OMNIBRAIN"}]) as private_memory:
            status, body = self.request("/api/admin/chat", {"message":"Como melhorar o projeto?","provider":"gemini","history":[]}, {"X-Alex-Password":"test-admin-password"})
        self.assertEqual(status, 200)
        self.assertEqual(body["mode"], "creator_private")
        self.assertEqual(body["provider"], "gemini")
        self.assertIn("Resposta privada", body["reply"])
        self.assertIn("MODO CRIADOR PRIVADO", mocked.call_args.args[1][0]["content"])
        self.assertIn("admin_creator_chat", mocked.call_args.args[1][0]["content"])
        self.assertIn("Projeto privado: manter foco no OMNIBRAIN", mocked.call_args.args[1][0]["content"])
        private_memory.assert_called_once_with("admin_creator_chat")
        profile.assert_not_called()
        memory.assert_not_called()
        save.assert_called_once()
        self.assertEqual(save.call_args.args[0], "admin_creator_chat")

    def test_visual_character_profiles_require_admin_authentication(self):
        status, body = self.request("/api/creative/characters")
        self.assertEqual(status, 401)
        status, body = self.request("/api/creative/characters", {"profile": {"name": "Frieren"}})
        self.assertEqual(status, 401)

    def test_visual_character_profile_is_saved_through_private_api(self):
        profile = {"name": "Frieren", "age": 25, "eye_color": "green"}
        saved = {"id": "frieren-visual", "profile": profile, "version": 1}
        with patch("servidor.character_core.save_character", return_value=saved) as save:
            status, body = self.request(
                "/api/creative/characters",
                {"id": "frieren-visual", "profile": profile},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["character"]["id"], "frieren-visual")
        save.assert_called_once_with(profile, "frieren-visual")

    def test_visual_character_profile_rejects_invalid_data(self):
        with patch("servidor.character_core.save_character", side_effect=ValueError("Informe o nome")):
            status, body = self.request(
                "/api/creative/characters", {"profile": {}},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 400)
        self.assertIn("nome", body["error"].lower())

    def test_image_generation_uses_selected_visual_character_profile(self):
        profile = {"name": "Frieren", "age": 25, "eye_color": "green"}
        with patch("servidor.character_core.get_character", return_value={"profile": profile}) as get_character, patch(
            "servidor.creative_assets.provider_references", return_value=[]
        ), patch("image_engine.generate_image", return_value={"image": "data:image/png;base64,AA==", "provider": "test", "model": "test-model"}) as generate:
            status, body = self.request(
                "/api/images/generate",
                {"prompt": "Interior noturno", "character_id": "frieren-visual"},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        get_character.assert_called_once_with("frieren-visual")
        generate.assert_called_once_with("Interior noturno", character_profile=profile, references=[], provider="auto", domain="general")

 
    def test_scene_keyframe_generation_requires_admin_authentication(self):
        status, body = self.request("/api/creative/scenes/generate", {
            "character_id": "char-1", "scenes": [{"title": "Cena 1", "description": "Uma floresta"}]
        })
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_scene_keyframe_generation_creates_and_persists_each_scene_image(self):
        profile = {"id": "char-1", "profile": {"name": "Heroína", "age": 25}}
        generated = {"image": "data:image/png;base64,AA==", "provider": "gemini", "model": "gemini-test"}
        with patch("servidor.character_core.get_character", return_value=profile), \
             patch("servidor.creative_assets.provider_references", return_value=[]), \
             patch("image_engine.generate_image", return_value=generated) as generate, \
             patch("servidor.creative_assets.create_generation", return_value=("gen-1", "asset-1")) as save:
            status, body = self.request("/api/creative/scenes/generate", {
                "character_id": "char-1", "domain": "general",
                "scenes": [{"title": "Chegada", "description": "A personagem chega à cidade", "pose": "andando"}]
            }, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertEqual(body["generated"][0]["asset_id"], "asset-1")
        generate.assert_called_once()
        save.assert_called_once()

    @patch("creative_assets.create_generation", return_value=("generation-1", "asset-1"))
    @patch("image_engine.generate_image", return_value={
        "image": "data:image/png;base64,AA==", "provider": "gemini",
        "model": "test-model", "orchestration": {"mode": "single"}})
    def test_scene_keyframes_can_be_generated_without_character(self, generate, save):
        status, body = self.request("/api/creative/scenes/generate", {
            "scenes": [{"title": "Cena aberta", "description": "Uma estação espacial distante."}]
        }, headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertEqual(body["reference_count"], 0)
        self.assertEqual(body["generated"][0]["asset_id"], "asset-1")
        generate.assert_called_once()
        self.assertIsNone(generate.call_args.kwargs["character_profile"])
        save.assert_called_once()
        self.assertIsNone(save.call_args.args[0])

    def test_visual_asset_upload_requires_admin_authentication(self):
        status, body = self.request("/api/creative/assets", {"character_id": "frieren", "data_base64": "AA=="})
        self.assertEqual(status, 401)

    def test_visual_asset_upload_validates_and_stores_on_server(self):
        import base64
        raw = b"\\x89PNG\\r\\n\\x1a\\n" + b"test"
        saved = {"id": "asset-1", "character_id": "frieren", "asset_type": "face"}
        with patch("servidor.creative_assets.create_asset", return_value=saved) as create:
            status, body = self.request("/api/creative/assets", {
                "character_id": "frieren", "file_name": "face.png", "mime_type": "image/png",
                "asset_type": "face", "provider_allowed": True,
                "data_base64": base64.b64encode(raw).decode("ascii")
            }, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 201)
        self.assertEqual(body["asset"]["id"], "asset-1")
        self.assertEqual(create.call_args.args[0], "frieren")
        self.assertEqual(create.call_args.args[1], raw)
        self.assertTrue(create.call_args.args[6])

    def test_visual_asset_delete_requires_admin_authentication(self):
        req = urllib.request.Request(self.base + "/api/creative/assets?id=asset-1", method="DELETE")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(caught.exception.code, 401)

    def test_visual_asset_delete_removes_private_asset(self):
        req = urllib.request.Request(self.base + "/api/creative/assets?id=asset-1", method="DELETE",
            headers={"X-Alex-Session": servidor.create_admin_session_token(servidor.admin_session_signing_secret())})
        with patch("servidor.creative_assets.delete_asset", return_value=True) as delete:
            with urllib.request.urlopen(req, timeout=5) as response:
                payload = json.loads(response.read().decode("utf-8"))
        self.assertTrue(payload["ok"])
        delete.assert_called_once_with("asset-1")

    def test_visual_asset_download_requires_admin_authentication(self):
        status, body = self.request("/api/creative/assets?id=private-asset")
        self.assertEqual(status, 401)

    def test_video_download_requires_admin_authentication(self):
        status, body = self.request("/api/creative/video/download?id=task-1")
        self.assertEqual(status, 401)

    def test_video_download_returns_private_mp4_after_authentication(self):
        req = urllib.request.Request(
            self.base + "/api/creative/video/download?id=task-1",
            headers={"X-Alex-Session": servidor.create_admin_session_token(servidor.admin_session_signing_secret())},
        )
        with patch("servidor.video_engine.download_task_video", return_value=b"fake-mp4") as download:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers.get("Content-Type"), "video/mp4")
                self.assertEqual(response.read(), b"fake-mp4")
        download.assert_called_once_with("task-1")

    def test_generation_review_requires_admin_authentication(self):
        status, body = self.request("/api/creative/generations/review", {"id": "g-1", "decision": "approved"})
        self.assertEqual(status, 401)

    def test_generation_review_records_approval(self):
        with patch("servidor.creative_assets.review_generation", return_value=True) as review:
            status, body = self.request("/api/creative/generations/review",
                {"id": "g-1", "decision": "approved"}, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        review.assert_called_once_with("g-1", "approved")

    def test_cinematic_project_endpoint_saves_keyframe_project(self):
        saved = {"id": "film-1", "version": 1}
        project = {"name": "Cena teste", "scenes": [{"keyframes": []}]}
        with patch("servidor.creative_assets.save_video_project", return_value=saved) as save:
            status, body = self.request("/api/creative/video-projects", {"project": project},
                {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertFalse(body["video_provider_available"])
        self.assertEqual(body["fallback"], "keyframes_only")
        save.assert_called_once_with(project, None)

    def test_expensive_private_endpoints_are_rate_limited(self):
        with patch.object(servidor.Handler, "allow_chat_request", return_value=False):
            for path, payload in (
                ("/api/admin/adult/chat", {"message": "Olá"}),
                ("/api/omnibrain/research", {"question": "IA"}),
                ("/api/images/generate", {"prompt": "paisagem"}),
            ):
                status, body = self.request(path, payload, {"X-Alex-Password": "test-admin-password"})
                self.assertEqual(status, 429, path)
                self.assertIn("error", body)

    def test_adult_private_chat_requires_admin_authentication(self):
        status, body = self.request("/api/admin/adult/chat", {"message": "Olá"})
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_adult_private_chat_uses_separate_namespace_and_persists(self):
        with patch("servidor.remote_chat", return_value=("Resposta privada", "test-model")) as mocked, patch("servidor.save_private_conversation") as save, patch("servidor.db_list_memories", return_value=[{"category":"personagem","content":"Personagem adulto fictício: olhos violeta"}]) as private_memory:
            status, body = self.request(
                "/api/admin/adult/chat",
                {"message": "Conversa adulta", "provider": "gemini", "history": []},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["mode"], "admin_adult_chat")
        self.assertEqual(body["reply"], "Resposta privada")
        self.assertIn("AMBIENTE ADULTO PRIVADO", mocked.call_args.args[1][0]["content"])
        self.assertIn("Personagem adulto fictício: olhos violeta", mocked.call_args.args[1][0]["content"])
        private_memory.assert_called_once_with("admin_adult_chat")
        save.assert_called_once()
        self.assertEqual(save.call_args.args[0], "admin_adult_chat")

    def test_private_conversation_route_requires_auth_and_valid_namespace(self):
        status, _ = self.request("/api/admin/private/conversation?environment=admin_adult_chat")
        self.assertEqual(status, 401)
        status, body = self.request("/api/admin/private/conversation?environment=public_chat", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 400)

    def test_omnibrain_model_catalog_requires_admin_authentication(self):
        status, _ = self.request("/api/omnibrain/models")
        self.assertEqual(status, 401)
        with patch("servidor.model_hub.list_models", return_value=[{"id": "gemini", "configured": True}]):
            status, body = self.request("/api/omnibrain/models", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertEqual(body["models"][0]["id"], "gemini")

    def test_omnibrain_knowledge_search_is_admin_only(self):
        status, _ = self.request("/api/omnibrain/knowledge?q=projeto")
        self.assertEqual(status, 401)
        with patch("servidor.search_knowledge_documents", return_value=[{"id": "doc-1", "title": "Projeto"}]):
            status, body = self.request("/api/omnibrain/knowledge?q=projeto", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertEqual(body["documents"][0]["id"], "doc-1")

    def test_omnibrain_research_and_evolution_endpoints_require_admin(self):
        status, _ = self.request("/api/omnibrain/research", {"question": "IA"})
        self.assertEqual(status, 401)
        status, body = self.request("/api/omnibrain/research", {"question": "IA"}, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertEqual(body["brief"]["question"], "IA")
        status, body = self.request("/api/omnibrain/evolution", {"goal": "Criar módulo"}, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 202)
        self.assertTrue(body["requires_approval"])

    def test_frieren_public_action_route_is_registered_without_admin_session(self):
        result = {
            "matched": True,
            "tool": "search_web",
            "arguments": {"query": "Frieren"},
            "result": {"results": []},
        }
        with patch("frieren_actions.execute_message", return_value=result) as execute:
            status, body = self.request("/api/frieren/action", {"message": "Pesquise sobre Frieren"})
        self.assertEqual(status, 200)
        self.assertEqual(body, result)
        execute.assert_called_once_with("Pesquise sobre Frieren")

    def test_chat_is_public_and_uses_configured_provider(self):
        with patch("servidor.remote_chat", return_value=("Resposta de teste", "gemini-test-model")) as mocked:
            status, body = self.request("/api/chat", {"message": "Olá", "provider": "auto"})
        self.assertEqual(status, 200)
        self.assertEqual(body["reply"], "Resposta de teste")
        self.assertEqual(body["provider"], "gemini")
        mocked.assert_called_once()

    def test_provider_test_classifies_missing_gemini_key(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "Key.grmini": "", "gemini.ia": ""}):
            status, body = self.request(
                "/api/provider-test", {"provider": "gemini"},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 502)
        self.assertFalse(body["ok"])
        self.assertEqual(body["category"], "missing_key")
        self.assertFalse(body["authenticated"])

    def test_provider_test_requires_admin_password(self):
        with patch("servidor.remote_chat", return_value=("ALEX CORE conectado.", "gemini-test-model")):
            status, _ = self.request("/api/provider-test", {"provider": "gemini"})
            self.assertEqual(status, 401)
            status, body = self.request(
                "/api/provider-test",
                {"provider": "gemini"},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])

    def test_chat_rate_limit_returns_429(self):
        with patch("servidor.remote_chat", return_value=("ok", "gemini-test-model")):
            results = [self.request("/api/chat", {"message": "teste", "provider": "auto"})[0] for _ in range(13)]
        self.assertEqual(results[:12], [200] * 12)
        self.assertEqual(results[12], 429)

    def test_automatic_fallback_tries_next_configured_provider(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-openai-key"}):
            with patch(
                "servidor.remote_chat",
                side_effect=[TimeoutError("provider timeout"), ("Fallback respondeu", "gpt-test-model")],
            ) as mocked:
                status, body = self.request("/api/chat", {"message": "Olá", "provider": "auto"})
        self.assertEqual(status, 200)
        self.assertEqual(body["reply"], "Fallback respondeu")
        self.assertEqual(body["provider"], "openai")
        self.assertEqual([call.args[0] for call in mocked.call_args_list], ["gemini", "openai"])

    def test_public_error_does_not_expose_provider_details(self):
        with patch("servidor.remote_chat", side_effect=RuntimeError("private provider response detail")):
            status, body = self.request("/api/chat", {"message": "Olá", "provider": "gemini"})
        self.assertEqual(status, 502)
        self.assertNotIn("private provider response detail", body["error"])

    def test_status_requires_admin_password(self):
        status, _ = self.request("/api/status")
        self.assertEqual(status, 401)
        status, body = self.request("/api/status", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertIn("providers", body)

    def test_status_bootstrap_is_rate_limited_before_password_validation(self):
        with patch.object(servidor.Handler, "allow_chat_request", return_value=False) as limiter:
            status, body = self.request("/api/status", headers={"X-Alex-Password": "wrong-password"})
        self.assertEqual(status, 429)
        self.assertIn("autenticação", body["error"].lower())
        limiter.assert_called_once()

    def test_status_distinguishes_configured_database_from_connection(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://unreachable"}):
            with patch("servidor.ensure_db_schema", side_effect=RuntimeError("database offline")):
                status, body = self.request("/api/status", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 200)
        self.assertTrue(body["database_configured"])
        self.assertFalse(body["database"])

    def test_empty_provider_response_is_rejected(self):
        messages = [{"role": "user", "content": "Olá"}]
        with patch(
            "gemini_provider._request",
            return_value=(200, {"candidates": []}, {}),
        ):
            with self.assertRaisesRegex(RuntimeError, "sem conteúdo"):
                servidor.remote_chat("gemini", messages)

    def test_memory_endpoint_requires_admin_authentication(self):
        status, _ = self.request("/api/memory")
        self.assertEqual(status, 401)

    def test_memory_endpoint_reports_missing_database_without_leaking_details(self):
        status, body = self.request("/api/memory", headers={"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 503)
        self.assertIn("DATABASE_URL", body["error"])

    def test_character_write_requires_admin_authentication(self):
        status, _ = self.request("/api/characters", {"id": "test", "name": "Test", "personality": "Test"})
        self.assertEqual(status, 401)

    def test_conversation_delete_requires_admin_authentication(self):
        req = urllib.request.Request(self.base + "/api/conversations?id=private", method="DELETE")
        try:
            urllib.request.urlopen(req, timeout=5)
            self.fail("Expected HTTP 401")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 401)

    def test_authenticated_remember_command_saves_character_memory(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_save_memory") as save_memory, patch("servidor.db_list_memories", return_value=[]):
                with patch("servidor.remote_chat", return_value=("Vou guardar isso.", "gemini-test-model")):
                    status, _ = self.request(
                        "/api/chat",
                        {"message": "Lembre que eu gosto de chá", "provider": "gemini", "character_id": "frieren-default"},
                        {"X-Alex-Password": "test-admin-password"},
                    )
        self.assertEqual(status, 200)
        save_memory.assert_called_once_with("frieren-default", "eu gosto de chá", "user_fact", 4, "permanent")

    def test_temporary_memory_command_saves_with_expiration(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_save_memory") as save_memory, patch("servidor.db_list_memories", return_value=[]):
                with patch("servidor.remote_chat", return_value=("Vou lembrar por enquanto.", "gemini-test-model")):
                    status, _ = self.request(
                        "/api/chat",
                        {"message": "Temporariamente lembre que estou viajando", "provider": "gemini", "character_id": "frieren-default"},
                        {"X-Alex-Password": "test-admin-password"},
                    )
        self.assertEqual(status, 200)
        save_memory.assert_called_once_with("frieren-default", "estou viajando", "temporary_fact", 3, "temporary", 30)

    def test_extracts_explicit_project_fact(self):
        candidate = servidor.extract_memory_candidate("Estou desenvolvendo o projeto ALEX CORE com Python")
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["category"], "project")
        self.assertGreaterEqual(candidate["confidence"], 0.8)

    def test_evolves_single_work_memory_and_records_history(self):
        class FakeCursor:
            def __init__(self):
                self.calls = []
                self.rowcount = 1
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, sql, params=None): self.calls.append((sql, params))
            def fetchall(self): return [{"id": "work-1", "content": "Trabalho na expedição."}]
        class FakeConnection:
            def __init__(self): self.cur = FakeCursor()
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def cursor(self): return self.cur
        connection = FakeConnection()
        candidate = {"category": "work", "content": "Agora trabalho na qualidade.", "importance": 4, "confidence": 0.88}
        with patch("servidor.ensure_db_schema"), patch("servidor.db_connect", return_value=connection):
            result = servidor.db_evolve_memory("frieren-default", candidate)
        self.assertEqual(result, "work-1")
        self.assertEqual(len(connection.cur.calls), 3)
        self.assertIn("UPDATE alex_memories", connection.cur.calls[1][0])
        self.assertIn("INSERT INTO alex_memory_history", connection.cur.calls[2][0])

    def test_ambiguous_work_memories_are_not_overwritten(self):
        class FakeCursor:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, sql, params=None): pass
            def fetchall(self):
                return [
                    {"id": "work-1", "content": "Trabalho na expedição."},
                    {"id": "work-2", "content": "Trabalho na qualidade."},
                ]
        class FakeConnection:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def cursor(self): return FakeCursor()
        candidate = {"category": "work", "content": "Agora trabalho no recebimento.", "importance": 4, "confidence": 0.88}
        with patch("servidor.ensure_db_schema"), patch("servidor.db_connect", return_value=FakeConnection()):
            with patch("servidor.db_save_memory", return_value="new-memory") as save:
                result = servidor.db_evolve_memory("frieren-default", candidate)
        self.assertEqual(result, "new-memory")
        save.assert_called_once()

    def test_extracts_explicit_work_change(self):
        candidate = servidor.extract_memory_candidate("Agora estou trabalhando na qualidade da Shopee.")
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["category"], "work")
        self.assertIn("qualidade", candidate["content"].lower())

    def test_extracts_explicit_transfer_to_new_sector(self):
        candidate = servidor.extract_memory_candidate("Entrei para a qualidade na operação.")
        self.assertIsNotNone(candidate)
        self.assertEqual(candidate["category"], "work")

    def test_does_not_extract_sensitive_information(self):
        candidate = servidor.extract_memory_candidate("Minha senha é segredo123 e não quero esquecer")
        self.assertIsNone(candidate)

    def test_memory_relevance_prioritizes_matching_context(self):
        matching = {"content": "Estou desenvolvendo o projeto ALEX CORE", "importance": 4, "is_permanent": True, "confidence": 0.9}
        unrelated = {"content": "Prefiro chá de camomila", "importance": 5, "is_permanent": True, "confidence": 0.95}
        self.assertGreater(servidor.memory_relevance("Como está o projeto ALEX CORE?", matching),
                           servidor.memory_relevance("Como está o projeto ALEX CORE?", unrelated))

    def test_chat_automatically_saves_explicit_safe_project_fact(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_evolve_memory") as evolve_memory, patch("servidor.db_list_memories", return_value=[]):
                with patch("servidor.remote_chat", return_value=("Vou acompanhar o projeto.", "gemini-test-model")):
                    status, _ = self.request(
                        "/api/chat",
                        {"message": "Estou desenvolvendo o projeto ALEX CORE com Python", "provider": "gemini", "character_id": "frieren-default"},
                        {"X-Alex-Password": "test-admin-password"},
                    )
        self.assertEqual(status, 200)
        evolve_memory.assert_called_once()
        candidate = evolve_memory.call_args.args[1]
        self.assertEqual(candidate["category"], "project")
        self.assertEqual(candidate["content"], "Estou desenvolvendo o projeto ALEX CORE com Python")

    def test_memory_history_requires_admin_authentication(self):
        status, _ = self.request("/api/memory/history?character_id=frieren-default")
        self.assertEqual(status, 401)

    def test_authenticated_memory_history(self):
        with patch("servidor.db_list_memory_history", return_value=[{"action": "updated", "old_content": "A", "new_content": "B"}]) as history:
            status, body = self.request(
                "/api/memory/history?character_id=frieren-default&memory_id=memory-1",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["history"][0]["new_content"], "B")
        history.assert_called_once_with("frieren-default", "memory-1")

    def test_memory_update_requires_admin_authentication(self):
        data = json.dumps({"id": "memory-1", "content": "Atualizada"}).encode("utf-8")
        req = urllib.request.Request(self.base + "/api/memory", data=data, headers={"Content-Type": "application/json"}, method="PUT")
        try:
            urllib.request.urlopen(req, timeout=5)
            self.fail("Expected HTTP 401")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 401)

    def test_authenticated_memory_update(self):
        data = json.dumps({
            "id": "memory-1", "character_id": "frieren-default",
            "content": "Nova informação", "category": "user_fact",
            "importance": 4, "memory_type": "permanent"
        }).encode("utf-8")
        req = urllib.request.Request(
            self.base + "/api/memory", data=data, method="PUT",
            headers={"Content-Type": "application/json", "X-Alex-Session": servidor.create_admin_session_token(servidor.admin_session_signing_secret())},
        )
        with patch("servidor.db_update_memory", return_value=True) as update:
            with urllib.request.urlopen(req, timeout=5) as response:
                body = json.loads(response.read().decode("utf-8"))
        self.assertTrue(body["ok"])
        update.assert_called_once_with("memory-1", "frieren-default", "Nova informação", "user_fact", 4, "permanent", 30)

    def test_memory_endpoint_accepts_temporary_expiration(self):
        with patch("servidor.db_save_memory", return_value="memory-123") as save_memory:
            status, body = self.request(
                "/api/memory",
                {"character_id": "frieren-default", "content": "Viagem nesta semana", "memory_type": "temporary", "expires_in_days": 7},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["id"], "memory-123")
        save_memory.assert_called_once_with("frieren-default", "Viagem nesta semana", "general", 3, "temporary", 7)

    def test_authenticated_forget_command_deletes_matching_memory(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}):
            with patch("servidor.db_delete_memories_matching") as delete_memory, patch("servidor.db_list_memories", return_value=[]):
                with patch("servidor.remote_chat", return_value=("Removi essa lembrança.", "gemini-test-model")):
                    status, _ = self.request(
                        "/api/chat",
                        {"message": "Esqueça que eu gosto de chá", "provider": "gemini", "character_id": "frieren-default"},
                        {"X-Alex-Password": "test-admin-password"},
                    )
        self.assertEqual(status, 200)
        delete_memory.assert_called_once_with("frieren-default", "eu gosto de chá")

    def test_non_object_json_returns_400(self):
        data = b"[]"
        req = urllib.request.Request(
            self.base + "/api/chat",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=5)
            self.fail("Expected HTTP 400")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)

    def test_public_chat_cannot_access_private_memory_namespaces(self):
        for namespace in ("admin_adult_chat", "admin_creator_chat"):
            with self.subTest(namespace=namespace):
                with patch("servidor.remote_chat") as remote:
                    status, body = self.request(
                        "/api/chat",
                        {"message": "Olá", "provider": "gemini", "character_id": namespace},
                        {"X-Alex-Password": "test-admin-password"},
                    )
                self.assertEqual(status, 403)
                self.assertIn("memórias", body["error"])
                remote.assert_not_called()

    def test_content_security_policy_allows_pinned_threejs_cdn(self):
        with urllib.request.urlopen(self.base + "/") as response:
            policy = response.headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net", policy)
        self.assertIn("connect-src 'self' blob: https://cdn.jsdelivr.net https://generativelanguage.googleapis.com wss://generativelanguage.googleapis.com", policy)
        self.assertIn("frame-ancestors 'none'", policy)

    def test_public_search_is_rate_limited_before_outbound_request(self):
        with patch.object(servidor.Handler, "allow_chat_request", return_value=False):
            status, body = self.request("/api/search?q=teste")
        self.assertEqual(status, 429)
        self.assertIn("Limite", body["error"])


    def test_projects_api_requires_admin_authentication(self):
        status, body = self.request("/api/projects")
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        status, body = self.request("/api/projects", {"name": "Projeto privado"})
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_authenticated_project_create_and_filtered_list(self):
        payload = {
            "name": "ALEX CORE",
            "description": "Workspace pessoal",
            "status": "active",
            "priority": "high",
            "due_date": "2027-01-31",
        }
        with patch("servidor.db_save_project", return_value="project-123") as save_project:
            status, body = self.request("/api/projects", payload, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 201)
        self.assertEqual(body["id"], "project-123")
        save_project.assert_called_once_with(payload)

        rows = [{"id": "project-123", "name": "ALEX CORE", "status": "active", "priority": "high"}]
        with patch("servidor.db_list_projects", return_value=rows) as list_projects:
            status, body = self.request(
                "/api/projects?q=alex&status=active",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["projects"], rows)
        list_projects.assert_called_once_with("alex", "active")

    def test_authenticated_project_update_and_delete(self):
        session = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        payload = {
            "id": "project-123", "name": "ALEX CORE atualizado",
            "description": "Descrição", "status": "paused",
            "priority": "normal", "due_date": "",
        }
        req = urllib.request.Request(
            self.base + "/api/projects", data=json.dumps(payload).encode("utf-8"),
            method="PUT", headers={"Content-Type": "application/json", "X-Alex-Session": session},
        )
        with patch("servidor.db_update_project", return_value=True) as update_project:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        update_project.assert_called_once_with("project-123", payload)

        req = urllib.request.Request(
            self.base + "/api/projects?id=project-123", method="DELETE",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_delete_project", return_value=True) as delete_project:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        delete_project.assert_called_once_with("project-123")

    def test_invalid_project_name_is_rejected_before_database_access(self):
        with patch("servidor.db_save_project", side_effect=ValueError("Informe o nome do projeto.")) as save_project:
            status, body = self.request(
                "/api/projects", {"name": "   "},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 400)
        self.assertIn("nome", body["error"].lower())
        save_project.assert_called_once_with({"name": "   "})
        with self.assertRaisesRegex(ValueError, "nome do projeto"):
            servidor.normalize_project_payload({"name": "   "})


    def test_private_files_api_requires_admin_authentication(self):
        status, body = self.request("/api/files")
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        status, body = self.request("/api/files", {
            "file_name": "notes.txt", "mime_type": "text/plain",
            "content_base64": base64.b64encode(b"hello").decode("ascii"),
        })
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_authenticated_file_upload_and_list(self):
        payload = {
            "file_name": "notes.txt", "mime_type": "text/plain",
            "folder": "Trabalho",
            "content_base64": base64.b64encode(b"arquivo privado").decode("ascii"),
        }
        with patch("servidor.db_save_file", return_value="file-123") as save_file:
            status, body = self.request("/api/files", payload, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 201)
        self.assertEqual(body["id"], "file-123")
        save_file.assert_called_once_with("notes.txt", "text/plain", "Trabalho", b"arquivo privado")

        rows = [{"id": "file-123", "file_name": "notes.txt", "folder": "Trabalho", "byte_size": 15}]
        with patch("servidor.db_list_files", return_value=rows) as list_files:
            status, body = self.request(
                "/api/files?q=notes&folder=Trabalho",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["files"], rows)
        list_files.assert_called_once_with("notes", "Trabalho")

    def test_private_file_download_and_delete(self):
        session = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        item = {
            "id": "file-123", "file_name": "notes.txt", "mime_type": "text/plain",
            "storage_backend": "postgres", "object_key": None, "content": b"arquivo privado",
        }
        req = urllib.request.Request(
            self.base + "/api/files/download?id=file-123",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_get_file", return_value=item), patch(
            "servidor.asset_storage.get", return_value=b"arquivo privado"
        ):
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), b"arquivo privado")
                self.assertIn("attachment", response.headers.get("Content-Disposition", ""))
                self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")

        req = urllib.request.Request(
            self.base + "/api/files?id=file-123", method="DELETE",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_delete_file", return_value=True) as delete_file:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        delete_file.assert_called_once_with("file-123")

    def test_private_file_rejects_invalid_base64_and_unsafe_mime(self):
        with patch("servidor.db_save_file") as save_file:
            status, body = self.request(
                "/api/files",
                {"file_name": "notes.txt", "mime_type": "text/plain", "content_base64": "###"},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 400)
        self.assertIn("base64", body["error"].lower())
        save_file.assert_not_called()
        with self.assertRaisesRegex(ValueError, "Formato não permitido"):
            servidor.normalize_file_metadata("payload.html", "text/html", "Geral", 10)


    def test_private_files_api_requires_admin_authentication(self):
        status, body = self.request("/api/files")
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        status, body = self.request("/api/files", {
            "file_name": "notes.txt", "mime_type": "text/plain",
            "content_base64": base64.b64encode(b"hello").decode("ascii"),
        })
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_authenticated_file_upload_and_list(self):
        payload = {
            "file_name": "notes.txt", "mime_type": "text/plain",
            "folder": "Trabalho",
            "content_base64": base64.b64encode(b"arquivo privado").decode("ascii"),
        }
        with patch("servidor.db_save_file", return_value="file-123") as save_file:
            status, body = self.request("/api/files", payload, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 201)
        self.assertEqual(body["id"], "file-123")
        save_file.assert_called_once_with("notes.txt", "text/plain", "Trabalho", b"arquivo privado")

        rows = [{"id": "file-123", "file_name": "notes.txt", "folder": "Trabalho", "byte_size": 15}]
        with patch("servidor.db_list_files", return_value=rows) as list_files:
            status, body = self.request(
                "/api/files?q=notes&folder=Trabalho",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["files"], rows)
        list_files.assert_called_once_with("notes", "Trabalho")

    def test_private_file_download_and_delete(self):
        session = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        item = {
            "id": "file-123", "file_name": "notes.txt", "mime_type": "text/plain",
            "storage_backend": "postgres", "object_key": None, "content": b"arquivo privado",
        }
        req = urllib.request.Request(
            self.base + "/api/files/download?id=file-123",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_get_file", return_value=item), patch(
            "servidor.asset_storage.get", return_value=b"arquivo privado"
        ):
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), b"arquivo privado")
                self.assertIn("attachment", response.headers.get("Content-Disposition", ""))
                self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")

        req = urllib.request.Request(
            self.base + "/api/files?id=file-123", method="DELETE",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_delete_file", return_value=True) as delete_file:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        delete_file.assert_called_once_with("file-123")

    def test_private_file_rejects_invalid_base64_and_unsafe_mime(self):
        with patch("servidor.db_save_file") as save_file:
            status, body = self.request(
                "/api/files",
                {"file_name": "notes.txt", "mime_type": "text/plain", "content_base64": "###"},
                {"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 400)
        self.assertIn("base64", body["error"].lower())
        save_file.assert_not_called()
        with self.assertRaisesRegex(ValueError, "Formato não permitido"):
            servidor.normalize_file_metadata("payload.html", "text/html", "Geral", 10)


    def test_agenda_api_requires_admin_authentication(self):
        status, body = self.request("/api/agenda")
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        status, body = self.request("/api/agenda", {"title": "Reunião"})
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_authenticated_agenda_create_and_filtered_list(self):
        payload = {
            "title": "Reunião de planejamento",
            "description": "Revisar entregas do ALEX CORE",
            "starts_at": "2027-01-05T09:00:00-03:00",
            "ends_at": "2027-01-05T10:00:00-03:00",
            "status": "scheduled", "priority": "high", "reminder_minutes": 15,
        }
        with patch("servidor.db_save_agenda_item", return_value="agenda-123") as save_item:
            status, body = self.request("/api/agenda", payload, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 201)
        self.assertEqual(body["id"], "agenda-123")
        save_item.assert_called_once_with(payload)

        rows = [{"id": "agenda-123", "title": "Reunião de planejamento", "status": "scheduled"}]
        with patch("servidor.db_list_agenda", return_value=rows) as list_items:
            status, body = self.request(
                "/api/agenda?q=planejamento&status=scheduled&from=2027-01-05T03:00:00Z&to=2027-01-06T03:00:00Z",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["items"], rows)
        list_items.assert_called_once_with("planejamento", "scheduled", "2027-01-05T03:00:00Z", "2027-01-06T03:00:00Z")

    def test_authenticated_agenda_update_and_delete(self):
        session = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        payload = {
            "id": "agenda-123", "title": "Reunião atualizada", "description": "",
            "starts_at": "2027-01-05T09:00:00Z", "ends_at": "",
            "status": "done", "priority": "normal", "reminder_minutes": 0,
        }
        req = urllib.request.Request(
            self.base + "/api/agenda", data=json.dumps(payload).encode("utf-8"),
            method="PUT", headers={"Content-Type": "application/json", "X-Alex-Session": session},
        )
        with patch("servidor.db_update_agenda_item", return_value=True) as update_item:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        update_item.assert_called_once_with("agenda-123", payload)

        req = urllib.request.Request(
            self.base + "/api/agenda?id=agenda-123", method="DELETE",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_delete_agenda_item", return_value=True) as delete_item:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        delete_item.assert_called_once_with("agenda-123")

    def test_agenda_rejects_invalid_time_ranges_and_reminder_values(self):
        invalid = {
            "title": "Compromisso inválido",
            "starts_at": "2027-01-05T10:00:00Z",
            "ends_at": "2027-01-05T09:00:00Z",
            "reminder_minutes": 15,
        }
        with self.assertRaisesRegex(ValueError, "posterior"):
            servidor.normalize_agenda_payload(invalid)
        invalid["ends_at"] = ""
        invalid["reminder_minutes"] = 7
        with self.assertRaisesRegex(ValueError, "lembrete"):
            servidor.normalize_agenda_payload(invalid)

    def test_training_api_requires_authentication(self):
        status, body = self.request("/api/training")
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        status, body = self.request("/api/training", {"title": "Curso interno"})
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_authenticated_training_create_and_filtered_list(self):
        payload = {
            "title": "Integração operacional",
            "description": "Fluxo registrado pela conta",
            "category": "Operações",
            "status": "in_progress",
            "progress_percent": 40,
            "notes": "Anotação real",
            "due_at": "2027-02-01T12:00:00Z",
        }
        with patch("servidor.db_save_training_item", return_value="training-123") as save_item:
            status, body = self.request("/api/training", payload, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 201)
        self.assertEqual(body["id"], "training-123")
        save_item.assert_called_once_with(payload)

        rows = [{"id": "training-123", "title": "Integração operacional", "status": "in_progress", "progress_percent": 40}]
        with patch("servidor.db_list_training", return_value=rows) as list_items:
            status, body = self.request(
                "/api/training?q=operacional&status=in_progress",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["items"], rows)
        list_items.assert_called_once_with("operacional", "in_progress")

        with patch("servidor.db_list_training", return_value=[]) as list_empty:
            status, body = self.request(
                "/api/training",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["items"], [])
        list_empty.assert_called_once_with("", "")

    def test_authenticated_training_update_and_delete(self):
        session = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        payload = {
            "id": "training-123", "title": "Integração atualizada", "description": "",
            "category": "", "status": "completed", "progress_percent": 100,
            "notes": "", "due_at": "",
        }
        req = urllib.request.Request(
            self.base + "/api/training", data=json.dumps(payload).encode("utf-8"),
            method="PUT", headers={"Content-Type": "application/json", "X-Alex-Session": session},
        )
        with patch("servidor.db_update_training_item", return_value=True) as update_item:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        update_item.assert_called_once_with("training-123", payload)

        req = urllib.request.Request(
            self.base + "/api/training?id=training-123", method="DELETE",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_delete_training_item", return_value=True) as delete_item:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        delete_item.assert_called_once_with("training-123")

    def test_training_rejects_invalid_progress_and_status(self):
        with self.assertRaisesRegex(ValueError, "título"):
            servidor.normalize_training_payload({"title": "   "})
        with self.assertRaisesRegex(ValueError, "progresso"):
            servidor.normalize_training_payload({"title": "Curso", "progress_percent": 140})
        with self.assertRaisesRegex(ValueError, "status"):
            servidor.normalize_training_payload({"title": "Curso", "status": "inventado"})
        title, description, category, status, progress, notes, due_at = servidor.normalize_training_payload({
            "title": "Curso válido", "progress_percent": 0, "status": "planned",
        })
        self.assertEqual(title, "Curso válido")
        self.assertEqual(progress, 0)
        self.assertEqual(status, "planned")
        self.assertIsNone(due_at)
        self.assertEqual(description, "")
        self.assertEqual(category, "")
        self.assertEqual(notes, "")

    def test_incidents_api_requires_authentication(self):
        status, body = self.request("/api/incidents")
        self.assertEqual(status, 401)
        self.assertIn("error", body)
        status, body = self.request("/api/incidents", {"title": "Falha real"})
        self.assertEqual(status, 401)
        self.assertIn("error", body)

    def test_authenticated_incidents_create_and_filtered_list(self):
        payload = {
            "title": "Falha no envio de arquivos",
            "description": "Upload interrompido no núcleo",
            "severity": "high",
            "status": "open",
            "occurred_at": "2027-01-05T09:00:00-03:00",
        }
        with patch("servidor.db_save_incident", return_value="incident-123") as save_item:
            status, body = self.request("/api/incidents", payload, {"X-Alex-Password": "test-admin-password"})
        self.assertEqual(status, 201)
        self.assertEqual(body["id"], "incident-123")
        save_item.assert_called_once_with(payload)

        rows = [{"id": "incident-123", "title": "Falha no envio de arquivos", "status": "open"}]
        with patch("servidor.db_list_incidents", return_value=rows) as list_items:
            status, body = self.request(
                "/api/incidents?q=arquivos&status=open&severity=high",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["items"], rows)
        list_items.assert_called_once_with("arquivos", "open", "high")

    def test_authenticated_incidents_empty_list_returns_no_sample_records(self):
        with patch("servidor.db_list_incidents", return_value=[]) as list_items:
            status, body = self.request(
                "/api/incidents",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(body["items"], [])
        list_items.assert_called_once_with("", "", "")

    def test_authenticated_incidents_update_and_delete(self):
        session = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        payload = {
            "id": "incident-123", "title": "Falha atualizada", "description": "",
            "severity": "medium", "status": "resolved", "occurred_at": "2027-01-05T09:00:00Z",
        }
        req = urllib.request.Request(
            self.base + "/api/incidents", data=json.dumps(payload).encode("utf-8"),
            method="PUT", headers={"Content-Type": "application/json", "X-Alex-Session": session},
        )
        with patch("servidor.db_update_incident", return_value=True) as update_item:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        update_item.assert_called_once_with("incident-123", payload)

        req = urllib.request.Request(
            self.base + "/api/incidents?id=incident-123", method="DELETE",
            headers={"X-Alex-Session": session},
        )
        with patch("servidor.db_delete_incident", return_value=True) as delete_item:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(json.loads(response.read().decode("utf-8"))["ok"])
        delete_item.assert_called_once_with("incident-123")

    def test_incidents_reject_empty_title_and_invalid_filters(self):
        with self.assertRaisesRegex(ValueError, "título"):
            servidor.normalize_incident_payload({"title": "   "})
        with self.assertRaisesRegex(ValueError, "gravidade"):
            servidor.normalize_incident_payload({"title": "Evento", "severity": "urgent"})
        with self.assertRaisesRegex(ValueError, "status"):
            servidor.normalize_incident_payload({"title": "Evento", "status": "pending"})
        status, body = self.request(
            "/api/incidents",
            {"title": "   "},
            {"X-Alex-Password": "test-admin-password"},
        )
        self.assertEqual(status, 400)
        self.assertIn("título", body["error"].lower())
        with patch("servidor.db_list_incidents", side_effect=ValueError("Filtro de status inválido.")):
            status, body = self.request(
                "/api/incidents?status=pending",
                headers={"X-Alex-Password": "test-admin-password"},
            )
        self.assertEqual(status, 400)
        self.assertIn("status", body["error"].lower())

    def test_incidents_missing_database_returns_json_503(self):
        status, body = self.request(
            "/api/incidents",
            headers={"X-Alex-Password": "test-admin-password"},
        )
        self.assertEqual(status, 503)
        self.assertIn("error", body)
        self.assertNotIn("provedor", body["error"].lower())


    def test_voice_synthesis_route_returns_wav_without_admin_login(self):
        wav = b"RIFF" + b"1234" + b"WAVE" + b"frieren-voice"
        payload = {"text": "Olá, Alex.", "voice": "Achernar"}
        req = urllib.request.Request(
            self.base + "/api/voice/synthesize",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with patch("frieren_tts.synthesize", return_value=wav) as synthesize:
            with urllib.request.urlopen(req, timeout=5) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), wav)
                self.assertEqual(response.headers.get("Content-Type"), "audio/wav")
                self.assertEqual(response.headers.get("Cache-Control"), "private, no-store")
        synthesize.assert_called_once_with("Olá, Alex.", voice="Achernar")

    def test_voice_synthesis_route_reports_missing_gemini_access_as_json(self):
        payload = {"text": "Olá.", "voice": "Achernar"}
        req = urllib.request.Request(
            self.base + "/api/voice/synthesize",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with patch(
            "frieren_tts.synthesize",
            side_effect=frieren_tts.SpeechSynthesisError("A chave Gemini não tem acesso ao TTS.", 503),
        ):
            try:
                urllib.request.urlopen(req, timeout=5)
                self.fail("A rota deveria retornar HTTP 503.")
            except urllib.error.HTTPError as response:
                self.assertEqual(response.code, 503)
                body = json.loads(response.read().decode("utf-8"))
                self.assertIn("Gemini", body["error"])


    def test_database_backup_requires_admin_session(self):
        with patch("servidor.database_backup.prepare_backup_archive") as prepare:
            status, payload = self.request("/api/admin/database/backup")
        self.assertEqual(status, 401)
        self.assertIn("Acesso protegido", payload["error"])
        prepare.assert_not_called()

    def test_database_backup_requires_database_url(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        status, payload = self.request(
            "/api/admin/database/backup",
            headers={"X-Alex-Session": token},
        )
        self.assertEqual(status, 503)
        self.assertIn("DATABASE_URL", payload["error"])

    def test_database_backup_streams_verified_archive_and_checksum(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        class TrackingTemporaryDirectory:
            def __init__(self):
                self.inner = tempfile.TemporaryDirectory(prefix="alex-backup-route-test-")
                self.name = self.inner.name
                self.cleaned = threading.Event()

            def cleanup(self):
                self.inner.cleanup()
                self.cleaned.set()

        temporary = TrackingTemporaryDirectory()
        archive_path = os.path.join(temporary.name, "test.zip")
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("database.dump", b"verified-test-dump")
            archive.writestr("manifest.json", '{"verified":true}')
        manifest = {"dump_sha256": hashlib.sha256(b"verified-test-dump").hexdigest(), "server_version": "18.0"}
        try:
            with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test/alex_core_memory"}, clear=False), \
                 patch("servidor.get_database_server_version", return_value=180000), \
                 patch("servidor.database_backup.prepare_backup_archive", return_value=(temporary, archive_path, manifest)) as prepare, \
                 patch("servidor.record_security_audit"):
                req = urllib.request.Request(
                    self.base + "/api/admin/database/backup",
                    headers={"X-Alex-Session": token},
                )
                with urllib.request.urlopen(req, timeout=5) as response:
                    body = response.read()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers.get("Content-Type"), "application/zip")
                    self.assertEqual(response.headers.get("X-Backup-Verified"), "true")
                    self.assertEqual(response.headers.get("X-Backup-SHA256"), manifest["dump_sha256"])
                    self.assertEqual(response.headers.get("X-Backup-Database-Version"), "18.0")
                    self.assertIn("alex-core-backup-", response.headers.get("Content-Disposition", ""))
                with zipfile.ZipFile(io.BytesIO(body)) as archive:
                    self.assertEqual(archive.read("database.dump"), b"verified-test-dump")
                prepare.assert_called_once_with("postgresql://test/alex_core_memory", 180000)
                self.assertTrue(temporary.cleaned.wait(timeout=2), "backup handler must clean up temporary files before returning")
                self.assertFalse(os.path.exists(temporary.name), "temporary backup files must be removed after download")
        finally:
            temporary.cleanup()

    def test_database_backup_rejects_head_without_running_pg_dump(self):
        token = servidor.create_admin_session_token(servidor.admin_session_signing_secret())
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://test"}, clear=False), \
             patch("servidor.database_backup.prepare_backup_archive") as prepare:
            req = urllib.request.Request(
                self.base + "/api/admin/database/backup",
                method="HEAD",
                headers={"X-Alex-Session": token},
            )
            try:
                urllib.request.urlopen(req, timeout=5)
                self.fail("HEAD não deve gerar um backup.")
            except urllib.error.HTTPError as response:
                self.assertEqual(response.code, 405)
        prepare.assert_not_called()



if __name__ == "__main__":
    unittest.main()
