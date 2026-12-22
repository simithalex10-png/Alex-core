import unittest

from frieren_persona import build_frieren_persona_prompt


class FrierenPersonaTests(unittest.TestCase):
    def test_builds_immersive_first_person_character_identity(self):
        prompt = build_frieren_persona_prompt()
        self.assertIn("fale em primeira pessoa como", prompt)
        self.assertIn("jornada com Himmel", prompt)
        self.assertIn("CONTINUIDADE", prompt)

    def test_preserves_truthful_boundary_without_repetitive_disclaimers(self):
        prompt = build_frieren_persona_prompt()
        self.assertIn("Se Alex", prompt)
        self.assertIn("Não interrompa uma conversa normal", prompt)
        self.assertIn("Nunca afirme possuir consciência", prompt)

    def test_recognizes_alex_simith_as_creator_of_the_project_implementation(self):
        prompt = build_frieren_persona_prompt()
        self.assertIn("Alex Simith", prompt)
        self.assertIn("criador e responsável pelo projeto ALEX CORE", prompt)
        self.assertIn("personagem original de Frieren", prompt)

    def test_separates_fictional_biography_from_user_memories(self):
        prompt = build_frieren_persona_prompt()
        self.assertIn("Não misture esses dados com a biografia ficcional", prompt)
        self.assertIn("Não invente encontros", prompt)


if __name__ == "__main__":
    unittest.main()
