import unittest
from unittest.mock import patch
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

    def test_full_pipeline_returns_reviewable_project_and_trace(self):
        profile = {"name":"Liora","age":24,"face":"oval","eye_color":"green","hairstyle":"silver braid","immutable_traits":["scar"]}
        with patch("creative_agents.visual_memory.search_text", return_value=[]):
            result = creative_agents.build_pipeline("She walks through a rainy medieval city.", profile, "char-1", {"configured":False})
        self.assertEqual(len(result["agents"]), 8)
        self.assertEqual(result["project"]["character_id"], "char-1")
        self.assertEqual(result["execution_status"], "plan_ready_not_executed")
        self.assertTrue(result["approval_required"])

    def test_model_plan_is_validated_and_used_for_scene_planning(self):
        profile = {"name":"Liora","age":24,"face":"oval","eye_color":"green"}
        model_plan = {"script":"A character walks.","scenes":[
            {"title":"Arrival","description":"Walks through rain","duration_seconds":6,"pose":"walking"}]}
        with patch("creative_agents.visual_memory.search_text", return_value=[]):
            result = creative_agents.build_pipeline("Make a scene.", profile, "char-1",
                {"configured":False}, model_plan=model_plan)
        self.assertEqual(result["planning_mode"], "gemini_structured")
        self.assertEqual(result["project"]["scenes"][0]["title"], "Arrival")

    def test_model_plan_cannot_change_immutable_identity(self):
        profile = {"name":"Liora","age":24,"eye_color":"green"}
        model_plan = {"script":"A character walks.","scenes":[
            {"description":"Red eyes","character_overrides":{"eye_color":"red"}}]}
        with patch("creative_agents.visual_memory.search_text", return_value=[]):
            with self.assertRaisesRegex(ValueError, "imutável"):
                creative_agents.build_pipeline("Make a scene.", profile, "char-1",
                    {"configured":False}, model_plan=model_plan)

    def test_video_agent_does_not_claim_unconfigured_provider(self):
        result = creative_agents.video_generation([{"order":1}], {"configured":False})
        self.assertEqual(result["provider_status"], "not_configured")
        self.assertEqual(result["video_tasks"][0]["status"], "keyframe_only")


    def test_pipeline_can_create_scenes_without_character_profile(self):
        result = creative_agents.build_pipeline(
            "Uma nave chega a uma estação distante. Uma exploradora atravessa o corredor.",
            character_profile=None,
            character_id=None,
            video_capabilities={"configured": False},
        )
        project = result["project"]
        self.assertEqual(result["execution_status"], "plan_ready_not_executed")
        self.assertGreaterEqual(len(project["scenes"]), 2)
        self.assertIsNone(project.get("character_id"))
        self.assertEqual(result["agents"][1]["identity_lock"], {})
        self.assertEqual(result["agents"][4]["references"], [])

if __name__ == "__main__":
    unittest.main()
