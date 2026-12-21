import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Frieren3DRuntimeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "frieren3d-runtime.js").read_text(encoding="utf-8")
        cls.docs = (ROOT / "docs" / "FRIEREN_3D_INTEGRATION.md").read_text(encoding="utf-8")
        cls.index = (ROOT / "index.html").read_text(encoding="utf-8")

    def test_runtime_requires_real_mount_and_model(self):
        self.assertIn("elemento mount obrigatório", self.source)
        self.assertIn("modelUrl para carregar um modelo real", self.source)

    def test_vrm_loader_and_expression_manager_are_used(self):
        self.assertIn("VRMLoaderPlugin", self.source)
        self.assertIn("expressionManager", self.source)
        self.assertIn("setValue(preset", self.source)

    def test_animation_playback_uses_real_gltf_clips(self):
        self.assertIn("gltf.animations || []", self.source)
        self.assertIn("this.clips.find", self.source)
        self.assertIn("if (!this.mixer || !clip) return false", self.source)

    def test_audio_lipsync_is_not_overclaimed(self):
        self.assertIn("real externally", self.source)
        self.assertIn("phoneme-level lip sync", self.docs)

    def test_existing_2d_fallback_and_boundaries_are_documented(self):
        self.assertIn("2D avatar remains the fallback", self.source)
        self.assertIn("existing", self.docs.lower())
        self.assertIn("not implemented", self.docs.lower())

    def test_model_replacement_disposes_previous_resources(self):
        self.assertIn("VRMUtils", self.source)
        self.assertIn("deepDispose", self.source)
        self.assertIn("this.scene.remove(previousRoot)", self.source)

    def test_concurrent_or_late_model_loads_are_discarded(self):
        self.assertIn("modelLoadToken", self.source)
        self.assertIn("token !== this.modelLoadToken", self.source)
        self.assertIn("this.disposed || token", self.source)

    def test_model_replacement_uncaches_the_previous_animation_root(self):
        self.assertIn("this.mixer.uncacheRoot(previousRoot)", self.source)
        self.assertIn("this.mixer = null;", self.source)

    def test_disposal_removes_camera_handlers_and_uncaches_active_mixer(self):
        self.assertIn("this.cameraControls?.()", self.source)
        self.assertIn("this.mixer.uncacheRoot(this.modelRoot)", self.source)
        self.assertIn("this.activeAction = null", self.source)

    def test_renderer_disposal_releases_internal_render_lists(self):
        self.assertIn("this.renderer.renderLists?.dispose?.()", self.source)

    def test_disposal_is_idempotent_and_disconnects_observer(self):
        self.assertIn("if (this.disposed) return", self.source)
        self.assertIn("this.resizeObserver?.disconnect()", self.source)
        self.assertIn("cancelAnimation()", self.source)

    def test_expression_weight_rejects_non_finite_values(self):
        self.assertIn("Number.isFinite(numericWeight)", self.source)


    def test_companion_page_offers_local_model_import_and_2d_fallback(self):
        self.assertIn('id="frieren3dFile"', self.index)
        self.assertIn('accept=".vrm,.glb,.gltf', self.index)
        self.assertIn('id="frieren3dFallback"', self.index)
        self.assertIn("URL.createObjectURL(file)", self.index)
        self.assertIn("URL.revokeObjectURL", self.index)

    def test_3d_viewer_has_mobile_camera_and_lighting_controls(self):
        self.assertIn("enableCameraControls()", self.source)
        self.assertIn("setLightIntensity(value)", self.source)
        self.assertIn("setActive(active)", self.source)
        self.assertIn('id="frieren3dLight"', self.index)

    def test_existing_chat_and_speech_drive_coarse_3d_talking_state(self):
        self.assertIn("frieren3dRuntime?.setTalking(true)", self.index)
        self.assertIn("frieren3dRuntime?.setTalking(false)", self.index)
        self.assertIn("não sincronização labial por fonemas", self.index.lower())

    def test_3d_rendering_pauses_when_companion_is_not_active(self):
        self.assertIn("frieren3dRuntime?.setActive(companion&&frieren3dActive&&!document.hidden)", self.index)
        self.assertIn("document.addEventListener('visibilitychange'", self.index)

if __name__ == "__main__":
    unittest.main()
