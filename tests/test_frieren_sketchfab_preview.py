import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FrierenSketchfabPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (ROOT / "index.html").read_text(encoding="utf-8")
        cls.docs = (ROOT / "docs" / "FRIEREN_3D_INTEGRATION.md").read_text(encoding="utf-8")

    def test_preview_uses_selected_frieren_model_and_sketchfab_embed(self):
        self.assertIn('id="frieren3dPreview"', self.index)
        self.assertIn("7a8121c761644ab6b88b95a45351253e/embed", self.index)
        self.assertIn("frame.allowFullscreen=true", self.index)

    def test_preview_discloses_creator_license_and_viewer_limitations(self):
        self.assertIn("VRChat Preview", self.index)
        self.assertIn("CC BY", self.index)
        self.assertIn("não importa a malha para edição de roupas", self.index)
        self.assertIn("não é oficial", self.index)
        self.assertIn("does not expose the mesh", self.docs)
        self.assertIn("underlying Frieren character remains third-party intellectual property", self.docs)

    def test_failed_local_import_after_preview_restores_the_2d_avatar(self):
        self.assertIn("if(!frieren3dRuntime&&!frieren3dObjectUrl)", self.index)
        self.assertIn("$('portrait').classList.remove('three-d-active');frieren3dActive=false", self.index)
        self.assertIn("$('frieren3dFallback').hidden=true", self.index)
    def test_preview_can_return_to_existing_avatar_and_clean_up_embed(self):
        self.assertIn("frieren3dEmbedFrame?.remove()", self.index)
        self.assertIn("frieren3dEmbedFrame=null", self.index)
        self.assertIn("three-d-active", self.index)


if __name__ == "__main__":
    unittest.main()
