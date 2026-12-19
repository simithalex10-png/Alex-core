import unittest
import creative_agents


class CreativeAgentTests(unittest.TestCase):
    def test_registry_has_eight_distinct_specialists(self):
        self.assertEqual(len(creative_agents.AGENTS), 8)
        self.assertEqual(len(set(creative_agents.AGENTS)), 8)

    def test_script_writer_splits_beats(self):
        result = creative_agents.script_writer("Chega à cidade. Começa a chover. Ela corre!")
        self.assertEqual(len(result["beats"]), 3)

    def test_character_designer_separates_fixed_and_variable(self):
        result = creative_agents.character_designer({"name":"Liora","age":24,"eye_color":"green"})
        self.assertEqual(result["identity_lock"]["eye_color"], "green")
        self.assertIn("wardrobe", result["allowed_changes"])

    def test_image_agent_requires_approval(self):
        result = creative_agents.image_generation([{"order":1,"description":"walk"}], {"name":"Liora"})
        self.assertTrue(result["image_tasks"][0]["requires_human_approval"])

    def test_video_agent_does_not_claim_unconfigured_provider(self):
        result = creative_agents.video_generation([{"order":1}], {"configured":False})
        self.assertEqual(result["provider_status"], "not_configured")
        self.assertEqual(result["video_tasks"][0]["status"], "keyframe_only")


if __name__ == "__main__":
    unittest.main()
