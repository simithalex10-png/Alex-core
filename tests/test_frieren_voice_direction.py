import unittest

import live_voice


class FrierenVoiceDirectionTests(unittest.TestCase):
    def test_live_voice_defaults_to_achernar(self):
        payload = live_voice.build_interaction_payload()
        self.assertEqual(payload["generation_config"]["speech_config"][0]["voice"], "Achernar")
        self.assertEqual(payload["generation_config"]["speech_config"][0]["language"], "pt-BR")

    def test_voice_direction_is_original_and_specific(self):
        instruction = live_voice.build_system_instruction()
        self.assertIn("registro médio", instruction)
        self.assertIn("neutralidade tranquila", instruction)
        self.assertIn("ironia seca", instruction)
        self.assertIn("nostalgia", instruction)
        self.assertIn("velocidade conversacional moderada, fluida", instruction)
        self.assertIn("identidade vocal original", instruction)
        self.assertIn("não tente reproduzir a voz", instruction.lower())

    def test_custom_persona_is_preserved(self):
        instruction = live_voice.build_system_instruction("Gosta de astronomia.")
        self.assertIn("Gosta de astronomia.", instruction)

    def test_invalid_voice_id_is_rejected(self):
        with self.assertRaises(live_voice.LiveVoiceError):
            live_voice.build_interaction_payload("../voice")


if __name__ == "__main__":
    unittest.main()
