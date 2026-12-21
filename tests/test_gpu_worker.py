"""GPU worker model selection and output geometry tests (CPU-only)."""
import unittest

import gpu_worker


class GPUWorkerPlanningTests(unittest.TestCase):
    def test_auto_uses_light_model_for_free_16gb_gpu(self):
        self.assertEqual(gpu_worker.choose_model_for_vram(15.8), "wan21")

    def test_auto_uses_wan22_only_with_24gb_vram(self):
        self.assertEqual(gpu_worker.choose_model_for_vram(24.0), "wan22")

    def test_auto_rejects_insufficient_vram(self):
        with self.assertRaises(RuntimeError):
            gpu_worker.choose_model_for_vram(8.0)

    def test_explicit_wan22_rejects_16gb_gpu(self):
        with self.assertRaises(RuntimeError):
            gpu_worker.choose_model_for_vram(16.0, "wan22")

    def test_explicit_wan21_rejects_less_than_9gb(self):
        with self.assertRaises(RuntimeError):
            gpu_worker.choose_model_for_vram(8.5, "wan21")

    def test_duration_maps_to_valid_temporal_frame_counts(self):
        self.assertEqual(gpu_worker.frame_count_for_duration(4), 65)
        self.assertEqual(gpu_worker.frame_count_for_duration(5), 81)
        self.assertEqual(gpu_worker.frame_count_for_duration(6), 97)

    def test_invalid_duration_is_rejected(self):
        with self.assertRaises(ValueError):
            gpu_worker.frame_count_for_duration(7)

    def test_landscape_dimensions(self):
        self.assertEqual(gpu_worker.dimensions_for_ratio("16:9"), (480, 832))

    def test_portrait_dimensions(self):
        self.assertEqual(gpu_worker.dimensions_for_ratio("9:16"), (832, 480))

    def test_invalid_aspect_ratio_is_rejected(self):
        with self.assertRaises(ValueError):
            gpu_worker.dimensions_for_ratio("1:1")


if __name__ == "__main__":
    unittest.main()
