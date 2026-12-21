"""Fast validation tests for GPU queue inputs; no database required."""
import unittest
from unittest.mock import patch

import gpu_jobs


class GPUJobValidationTests(unittest.TestCase):
    def test_rejects_empty_prompt_before_database_access(self):
        with patch.object(gpu_jobs, "ensure_schema") as ensure:
            with self.assertRaises(ValueError):
                gpu_jobs.create_job("")
            ensure.assert_not_called()

    def test_rejects_oversized_prompt_before_database_access(self):
        with patch.object(gpu_jobs, "ensure_schema") as ensure:
            with self.assertRaises(ValueError):
                gpu_jobs.create_job("x" * (gpu_jobs.MAX_PROMPT_CHARS + 1))
            ensure.assert_not_called()

    def test_rejects_unsupported_duration(self):
        with patch.object(gpu_jobs, "ensure_schema") as ensure:
            with self.assertRaises(ValueError):
                gpu_jobs.create_job("A cinematic landscape", duration_seconds=12)
            ensure.assert_not_called()

    def test_rejects_unsupported_aspect_ratio(self):
        with patch.object(gpu_jobs, "ensure_schema") as ensure:
            with self.assertRaises(ValueError):
                gpu_jobs.create_job("A cinematic landscape", aspect_ratio="1:1")
            ensure.assert_not_called()

    def test_rejects_invalid_mp4_before_database_access(self):
        with patch.object(gpu_jobs, "ensure_schema") as ensure:
            with self.assertRaises(ValueError):
                gpu_jobs.finish_job("job", "worker", "succeeded", video=b"not-an-mp4")
            ensure.assert_not_called()

    def test_rejects_video_above_storage_limit(self):
        with patch.object(gpu_jobs, "ensure_schema") as ensure:
            with self.assertRaises(ValueError):
                gpu_jobs.finish_job("job", "worker", "succeeded",
                                    video=b"0" * (gpu_jobs.MAX_VIDEO_BYTES + 1))
            ensure.assert_not_called()

    def test_lease_extension_rejects_missing_ids_before_database_access(self):
        with patch.object(gpu_jobs, "ensure_schema") as ensure:
            with self.assertRaises(ValueError):
                gpu_jobs.extend_lease("", "worker")
            with self.assertRaises(ValueError):
                gpu_jobs.extend_lease("job", "")
            ensure.assert_not_called()


if __name__ == "__main__":
    unittest.main()
