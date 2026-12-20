import unittest

import provider_gateway


class ProviderGatewayTests(unittest.TestCase):
    def setUp(self):
        with provider_gateway._LOCK:
            provider_gateway._STATES.clear()

    def test_rank_preserves_preference_before_metrics(self):
        self.assertEqual(
            provider_gateway.rank_providers(["openai", "gemini"]),
            ["gemini", "openai"],
        )

    def test_failure_cooldown_moves_provider_to_end(self):
        provider_gateway.record_result("gemini", False, 100, "rate_limit")
        provider_gateway.record_result("gemini", False, 100, "rate_limit")
        self.assertEqual(
            provider_gateway.rank_providers(["gemini", "openai"]),
            ["openai", "gemini"],
        )

    def test_success_clears_cooldown_and_updates_latency(self):
        provider_gateway.record_result("gemini", False, 100, "timeout")
        provider_gateway.record_result("gemini", False, 100, "timeout")
        provider_gateway.record_result("gemini", True, 80)
        state = provider_gateway.snapshot(["gemini"])["providers"][0]
        self.assertFalse(state["cooling_down"])
        self.assertEqual(state["last_result"], "success")
        self.assertEqual(state["successes"], 1)

    def test_snapshot_does_not_expose_prompt_or_credentials(self):
        provider_gateway.record_result("openai", False, 50, "auth_error")
        snapshot = provider_gateway.snapshot(["openai"])
        self.assertNotIn("prompt", str(snapshot).lower())
        self.assertNotIn("api_key", str(snapshot).lower())


if __name__ == "__main__":
    unittest.main()
