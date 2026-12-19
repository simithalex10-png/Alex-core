import os
import unittest
from unittest.mock import patch
import video_engine


class VideoEngineTests(unittest.TestCase):
    def test_provider_is_not_configured_without_gcp_credentials_and_bucket(self):
        with patch.dict(os.environ, {}, clear=True):
            caps = video_engine.provider_capabilities()["vertex_veo"]
        self.assertFalse(caps["configured"])
        self.assertIn("GOOGLE_SERVICE_ACCOUNT_JSON", caps["requirements"])

    def test_only_real_veo_models_are_allowed(self):
        self.assertEqual(video_engine.ALLOWED_MODELS, {"veo-3.1-generate-001", "veo-3.1-fast-generate-001"})

    def test_duration_validation_happens_before_network_or_credentials(self):
        with self.assertRaisesRegex(ValueError, "4, 6 ou 8"):
            video_engine.start_generation("scene", duration_seconds=10)

    def test_aspect_ratio_validation(self):
        with self.assertRaisesRegex(ValueError, "16:9 ou 9:16"):
            video_engine.start_generation("scene", aspect_ratio="1:1")

    def test_image_video_requires_supported_mime(self):
        with self.assertRaisesRegex(ValueError, "PNG ou JPEG"):
            video_engine.start_generation("scene", image_bytes=b"image", image_mime="image/webp")

    def test_endpoint_uses_vertex_region(self):
        settings = {"location":"us-central1","project":"alex-project","model":"veo-3.1-fast-generate-001"}
        self.assertEqual(video_engine._endpoint(settings,"predictLongRunning"),
            "https://us-central1-aiplatform.googleapis.com/v1/projects/alex-project/locations/us-central1/publishers/google/models/veo-3.1-fast-generate-001:predictLongRunning")


if __name__ == "__main__":
    unittest.main()
