import unittest
import story_core


class StoryCoreTests(unittest.TestCase):
    def setUp(self):
        self.story = story_core.new_story(
            "Noite em Arcádia", "Duas pessoas se encontram numa cidade flutuante.",
            [{"name": "Lia", "age": 24, "personality": "Curiosa"}],
        )

    def test_rejects_underage_characters(self):
        with self.assertRaises(ValueError):
            story_core.normalize_character({"name": "X", "age": 17})

    def test_chapter_and_choice_branch(self):
        story = story_core.add_chapter(self.story, "A cidade acende suas luzes.",
            [{"label": "Seguir a música"}, {"label": "Voltar para casa"}])
        selected = story_core.choose(story, story["history"][-1]["choices"][0]["id"])
        self.assertEqual(selected["chapter"], 2)
        self.assertEqual(selected["history"][-1]["choice"], "Seguir a música")

    def test_prompt_contains_user_direction(self):
        prompt = story_core.build_generation_prompt(self.story, "Deixe a cena mais misteriosa.")
        self.assertIn("mais misteriosa", prompt)


if __name__ == "__main__":
    unittest.main()
