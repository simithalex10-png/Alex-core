import unittest
from pathlib import Path


class RenderBlueprintTests(unittest.TestCase):
    def test_production_deploys_on_main_commit(self):
        blueprint = (Path(__file__).resolve().parents[1] / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("autoDeployTrigger: commit", blueprint)
        self.assertNotIn("maxShutdownDelaySeconds", blueprint)
        self.assertIn("healthCheckPath: /health", blueprint)


if __name__ == "__main__":
    unittest.main()
