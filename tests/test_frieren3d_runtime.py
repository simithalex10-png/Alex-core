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
        self.assertIn("real externamente", self.source)
        self.assertIn("phoneme-level lip sync", self.docs)

    def test_existing_2d_fallback_and_boundaries_are_documented(self):
        self.assertIn("2D avatar remains the fallback", self.source)
        self.assertIn("existing", self.docs.lower())
        self.assertIn("not implemented", self.docs.lower())


if __name__ == "__main__":
    unittest.main()
