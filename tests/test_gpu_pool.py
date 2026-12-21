"""Pure validation tests for GPU worker identities."""
import unittest

import gpu_pool


class GPUWorkerIdentityTests(unittest.TestCase):
    def test_worker_id_keeps_safe_characters(self):
        self.assertEqual(gpu_pool._worker_id("kaggle-t4_01:west"), "kaggle-t4_01:west")

    def test_worker_id_strips_unsafe_characters(self):
        self.assertEqual(gpu_pool._worker_id("gpu worker/01"), "gpuworker01")

    def test_worker_id_rejects_empty_or_unsafe_value(self):
        with self.assertRaises(ValueError):
            gpu_pool._worker_id("///")


if __name__ == "__main__":
    unittest.main()
