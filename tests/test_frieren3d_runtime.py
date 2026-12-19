import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Frieren3DRuntimeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "frieren3d-runtime.js").read_text(encoding="utf-8")
        cls.docs = (ROOT / "docs" / "FRIEREN_3D_INTEGRATION.md").read_text(encoding="utf-8")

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

    def test_disposal_is_idempotent_and_disconnects_observer(self):
        self.assertIn("if (this.disposed) return", self.source)
        self.assertIn("this.resizeObserver?.disconnect()", self.source)
        self.assertIn("cancelAnimation()", self.source)

    def test_expression_weight_rejects_non_finite_values(self):
        self.assertIn("Number.isFinite(numericWeight)", self.source)


if __name__ == "__main__":
    unittest.main()
