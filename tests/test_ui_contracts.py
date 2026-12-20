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

    def test_video_generation_is_disabled_until_vertex_credentials_exist(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("generateButton.disabled=!veo.configured", html)
        self.assertIn("$('visionVideoGenerate').disabled=true", html)
        self.assertIn("Configure as credenciais do Google Cloud e o bucket GCS", html)


if __name__ == "__main__":
    unittest.main()
