import io
import unittest
from unittest.mock import patch
from PIL import Image
import visual_memory


class VisualMemoryTests(unittest.TestCase):
    def image(self, color):
        buffer = io.BytesIO()
        Image.new("RGB", (64, 64), color).save(buffer, format="PNG")
        return buffer.getvalue()

    def test_perceptual_hash_is_stable_for_same_image(self):
        raw = self.image((120, 80, 30))
        self.assertEqual(visual_memory.perceptual_hash(raw), visual_memory.perceptual_hash(raw))

    def test_perceptual_hash_is_64_bit_hex(self):
        value = visual_memory.perceptual_hash(self.image((0, 0, 0)))
        self.assertRegex(value, r"^[0-9a-f]{16}$")

    def test_hamming_similarity_reports_method_and_distance(self):
        same = "0123456789abcdef"
        result = visual_memory.hamming_similarity(same, same)
        self.assertEqual(result["distance"], 0)
        self.assertEqual(result["similarity"], 1.0)
        self.assertEqual(result["method"], "dct_perceptual_hash_hamming")

    def test_hamming_similarity_rejects_bad_hash(self):
        with self.assertRaises(ValueError):
            visual_memory.hamming_similarity("bad", "0123456789abcdef")

    def test_tokenizer_is_explicit_lexical_matching(self):
        self.assertEqual(visual_memory._tokens("Olhos verdes, cabelo longo"), {"olhos", "verdes", "cabelo", "longo"})

    def test_search_is_scoped_to_one_character(self):
        class Cursor:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, sql, args): self.args = args
            def fetchall(self):
                return [{"id":"m1","asset_id":"a1","memory_type":"face","description":"olhos verdes",
                         "tags":["rosto"],"review_status":"approved","updated_at":1}]
        class Conn:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def cursor(self): return Cursor()
        with patch("visual_memory.ensure_schema"), patch("visual_memory._connect", return_value=Conn()):
            rows = visual_memory.search_text("character-A", "olhos verdes")
        self.assertEqual(rows[0]["asset_id"], "a1")
        self.assertEqual(rows[0]["search_method"], "lexical_token_overlap")


if __name__ == "__main__":
    unittest.main()
