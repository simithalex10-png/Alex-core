import unittest

import character_core


class CharacterIdentityTests(unittest.TestCase):
    def test_normalizes_visual_identity_fields(self):
        profile = character_core.normalize_profile({
            "name": "  Frieren  ",
            "age": 25,
            "face": "oval face, delicate features",
            "eye_color": "emerald green",
            "hairstyle": "long silver hair",
            "accessories": "small blue ribbon",
            "proportions": "slender adult proportions",
            "art_direction": "premium anime illustration",
            "palette": "silver, blue and muted violet",
        })
        self.assertEqual(profile["name"], "Frieren")
        self.assertEqual(profile["age"], 25)
        self.assertEqual(profile["eye_color"], "emerald green")

    def test_rejects_unknown_fields(self):
        with self.assertRaisesRegex(ValueError, "Campos não permitidos"):
            character_core.normalize_profile({"name": "Frieren", "admin": True})

    def test_rejects_invalid_reference_urls(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            character_core.normalize_profile({
                "name": "Frieren", "reference_images": [{"url": "http://example.com/ref.png"}]
            })

    def test_builds_identity_lock_separately_from_scene(self):
        profile = {
            "name": "Frieren", "age": 25, "face": "oval face",
            "eye_color": "green", "hairstyle": "long silver hair",
            "accessories": "blue ribbon", "proportions": "slender",
            "art_direction": "premium anime", "palette": "silver and blue",
            "negative_constraints": "do not change eye color or face shape",
            "wardrobe": "navy evening dress",
        }
        prompt = character_core.build_identity_prompt(profile, "Seated in an elegant room at night.")
        self.assertIn("CHARACTER IDENTITY LOCK", prompt)
        self.assertIn("Exact eye color: green", prompt)
        self.assertIn("SCENE DIRECTION", prompt)
        self.assertIn("elegant room at night", prompt)

    def test_requires_a_character_name(self):
        with self.assertRaisesRegex(ValueError, "nome"):
            character_core.normalize_profile({"age": 25})


if __name__ == "__main__":
    unittest.main()
