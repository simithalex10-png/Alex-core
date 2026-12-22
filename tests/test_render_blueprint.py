import unittest
from pathlib import Path


class RenderBlueprintTests(unittest.TestCase):
    def test_production_deploy_waits_for_successful_checks(self):
        blueprint = (Path(__file__).resolve().parents[1] / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("autoDeployTrigger: checksPass", blueprint)
        self.assertNotIn("autoDeployTrigger: commit", blueprint)
        self.assertNotIn("maxShutdownDelaySeconds", blueprint)
        self.assertIn("healthCheckPath: /health", blueprint)
        self.assertIn("key: ALEX_ACCESS_PASSWORD_HASH", blueprint)
        self.assertIn("key: ALEX_SESSION_SIGNING_KEY", blueprint)


if __name__ == "__main__":
    unittest.main()
