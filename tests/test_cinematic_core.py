import unittest
import cinematic_core


class CinematicCoreTests(unittest.TestCase):
    def profile(self):
        return {"name":"Liora","age":24,"face":"oval","eye_color":"green","hairstyle":"silver braid","immutable_traits":["scar"]}

    def test_scene_inherits_wardrobe_and_identity(self):
        project = {"name":"Rain sequence","scenes":[
            {"title":"Arrival","description":"walks","character_overrides":{"wardrobe":"cloak"}},
            {"title":"Market","description":"stops","pose":"standing"}]}
        result = cinematic_core.build_continuity(project, self.profile())
        self.assertEqual(result["scenes"][1]["continuity"]["inherited_state"]["wardrobe"], "cloak")
        self.assertEqual(result["scenes"][0]["continuity"]["immutable_identity"]["eye_color"], "green")

    def test_scene_cannot_override_immutable_identity(self):
        project = {"name":"bad","scenes":[{"character_overrides":{"eye_color":"red"}}]}
        with self.assertRaisesRegex(ValueError, "imutável"):
            cinematic_core.build_continuity(project, self.profile())

    def test_total_duration_and_timeline(self):
        result = cinematic_core.build_continuity({"name":"short","scenes":[{"duration_seconds":4},{"duration_seconds":8}]}, self.profile())
        self.assertEqual(result["total_duration_seconds"], 12)
        self.assertEqual(cinematic_core.sequence_summary(result)["scene_count"], 2)

    def test_invalid_aspect_ratio_rejected(self):
        with self.assertRaises(ValueError):
            cinematic_core.normalize_project({"name":"bad","aspect_ratio":"5:7"})

    def test_scene_limit_is_enforced(self):
        with self.assertRaises(ValueError):
            cinematic_core.normalize_project({"name":"long","scenes":[{} for _ in range(81)]})


if __name__ == "__main__":
    unittest.main()
