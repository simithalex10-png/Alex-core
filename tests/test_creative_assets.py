import unittest
from unittest.mock import patch

import creative_assets
import image_engine
import character_core


class VisualAssetValidationTests(unittest.TestCase):
    def test_accepts_png_jpeg_and_webp_signatures(self):
        self.assertEqual(creative_assets.validate_image(b"\x89PNG\r\n\x1a\nbody", "image/png"), "image/png")
        self.assertEqual(creative_assets.validate_image(b"\xff\xd8\xffbody", "image/jpeg"), "image/jpeg")
        self.assertEqual(creative_assets.validate_image(b"RIFFxxxxWEBPbody", "image/webp"), "image/webp")

    def test_rejects_mime_spoofing(self):
        with self.assertRaisesRegex(ValueError, "MIME"):
            creative_assets.validate_image(b"\x89PNG\r\n\x1a\nbody", "image/jpeg")

    def test_rejects_svg_and_unknown_file_types(self):
        with self.assertRaisesRegex(ValueError, "Formato inválido"):
            creative_assets.validate_image(b"<svg></svg>", "image/svg+xml")

    def test_rejects_oversized_files(self):
        with self.assertRaisesRegex(ValueError, "8 MB"):
            creative_assets.validate_image(b"\x89PNG\r\n\x1a\n" + b"x" * (creative_assets.MAX_IMAGE_BYTES + 1), "image/png")

    def test_asset_types_are_allowlisted(self):
        self.assertEqual(creative_assets.ASSET_TYPES,
            {"primary", "face", "full_body", "outfit", "style", "generated"})


class VisualProviderTests(unittest.TestCase):
    def test_gemini_capabilities_are_explicit(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test"}, clear=False):
            caps = image_engine.provider_capabilities()["gemini"]
        self.assertIn("image_to_image", caps["tasks"])
        self.assertTrue(caps["multiple_references"])
        self.assertFalse(caps["inpainting"])
        self.assertFalse(caps["outpainting"])
        self.assertFalse(caps["video"])

    def test_gemini_adapter_forwards_reference_image_parts(self):
        raw = b"\x89PNG\r\n\x1a\nreference"
        fake = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": "aGVsbG8="}}]}}]}
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}, clear=False), patch(
            "image_engine._post_json", return_value=fake
        ) as post:
            result = image_engine._gemini_image("preserve this character", [{"content": raw, "mime_type": "image/png"}])
        self.assertEqual(result["task"], "image_to_image")
        payload = post.call_args.args[1]
        self.assertEqual(payload["contents"][0]["parts"][0]["inlineData"]["mimeType"], "image/png")
        self.assertEqual(payload["contents"][0]["parts"][1]["text"], "preserve this character")

    def test_openai_edit_adapter_forwards_reference_files(self):
        raw = bytes.fromhex("89504e470d0a1a0a") + b"reference"
        fake = {"data": [{"b64_json": "aGVsbG8="}]}
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}, clear=False), patch(
            "image_engine._openai_request_multipart", return_value=fake
        ) as request:
            result = image_engine._openai_image("edit this character", [{"content": raw, "mime_type": "image/png"}])
        self.assertEqual(result["task"], "image_to_image")
        self.assertEqual(request.call_args.args[1]["prompt"], "edit this character")
        self.assertEqual(request.call_args.args[2][0][0], "image[]")
        self.assertEqual(request.call_args.args[2][0][3], raw)

    def test_provider_references_require_both_consent_and_approval(self):
        class Cursor:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, sql, args): self.sql = sql
            def fetchall(self): return []
        class Conn:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def cursor(self): self.c = Cursor(); return self.c
        connection = Conn()
        with patch("creative_assets.ensure_schema"), patch("creative_assets._connect", return_value=connection):
            self.assertEqual(creative_assets.provider_references("char-1", query="face"), [])
        self.assertIn("provider_allowed=TRUE", connection.c.sql)
        self.assertIn("review_status='approved'", connection.c.sql)

    def test_provider_fallback_only_uses_configured_adapters(self):
        with patch("image_engine.provider_capabilities", return_value={
            "gemini": {"configured": True}, "openai": {"configured": True}
        }), patch("image_engine._gemini_image", side_effect=RuntimeError("offline")), patch(
            "image_engine._openai_image", return_value={"image": "data:image/png;base64,aGVsbG8=", "provider": "openai", "model": "test"}
        ) as openai:
            result = image_engine.generate_image("test", provider="auto")
        self.assertEqual(result["provider"], "openai")
        openai.assert_called_once()


class CharacterSchemaTests(unittest.TestCase):
    def test_normalizes_immutable_and_variable_traits_and_outfits(self):
        item = character_core.normalize_profile({
            "name": "Frieren", "immutable_traits": ["silver hair", "green eyes"],
            "variable_traits": ["outfit", "pose"], "outfits": ["Travel clothes"]
        })
        self.assertEqual(item["immutable_traits"], ["silver hair", "green eyes"])
        self.assertEqual(item["variable_traits"], ["outfit", "pose"])
        self.assertEqual(item["outfits"][0]["name"], "Travel clothes")

    def test_identity_prompt_includes_immutable_traits(self):
        prompt = character_core.build_identity_prompt({
            "name": "Frieren", "immutable_traits": ["green eyes", "pointed ears"]
        }, "walking in a forest")
        self.assertIn("IMMUTABLE CHARACTER TRAITS", prompt)
        self.assertIn("green eyes", prompt)
        self.assertIn("SCENE DIRECTION", prompt)


if __name__ == "__main__":
    unittest.main()
