import unittest
from unittest.mock import patch

import creative_orchestrator


class CreativeOrchestratorTests(unittest.TestCase):
    def test_parallel_candidates_are_compared_and_best_is_selected(self):
        engine = type("Engine", (), {})()
        engine.provider_capabilities = lambda: {
            "gemini": {"configured": True}, "openai": {"configured": True}}
        engine._gemini_image = lambda prompt, refs: {
            "image": "data:image/png;base64,AA==", "provider": "gemini", "model": "g"}
        engine._openai_image = lambda prompt, refs: {
            "image": "data:image/png;base64,AQ==", "provider": "openai", "model": "o"}
        with patch.object(creative_orchestrator, "_judge", return_value=(1, "OpenAI venceu na avaliação")) as judge:
            result = creative_orchestrator.generate(engine, "brief", [])
        self.assertEqual(result["provider"], "openai")
        self.assertEqual(result["orchestration"]["mode"], "collaborative")
        self.assertEqual(set(result["orchestration"]["providers_used"]), {"gemini", "openai"})
        self.assertEqual(result["orchestration"]["judge"], "gemini-vision")
        judge.assert_called_once()

    def test_uses_available_provider_when_other_provider_fails(self):
        engine = type("Engine", (), {})()
        engine.provider_capabilities = lambda: {
            "gemini": {"configured": True}, "openai": {"configured": True}}
        engine._gemini_image = lambda prompt, refs: (_ for _ in ()).throw(RuntimeError("offline"))
        engine._openai_image = lambda prompt, refs: {
            "image": "data:image/png;base64,AQ==", "provider": "openai", "model": "o"}
        result = creative_orchestrator.generate(engine, "brief", [])
        self.assertEqual(result["provider"], "openai")
        self.assertEqual(result["orchestration"]["candidate_count"], 1)
        self.assertIn("gemini: offline", result["orchestration"]["provider_errors"])


if __name__ == "__main__":
    unittest.main()
