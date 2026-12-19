import unittest
from unittest.mock import patch
import asset_storage


class AssetStorageTests(unittest.TestCase):
    def test_default_backend_is_postgres_without_s3_credentials(self):
        with patch.dict("os.environ", {}, clear=True):
            info = asset_storage.status()
            stored = asset_storage.put("asset-1", b"image", "image/png", "abc")
        self.assertEqual(info["backend"], "postgres")
        self.assertFalse(info["s3_configured"])
        self.assertEqual(stored["content"], b"image")
        self.assertIsNone(stored["object_key"])

    def test_explicit_s3_without_credentials_fails_closed(self):
        with patch.dict("os.environ", {"ALEX_ASSET_STORAGE_BACKEND":"s3"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "S3 exige"):
                asset_storage.put("asset-1", b"image", "image/png", "abc")

    def test_s3_upload_and_private_retrieval_use_object_key(self):
        class Body:
            def read(self): return b"private-bytes"
        class Client:
            def __init__(self): self.put = None; self.deleted = None
            def put_object(self, **kwargs): self.put = kwargs
            def get_object(self, **kwargs): return {"Body": Body()}
            def delete_object(self, **kwargs): self.deleted = kwargs
        client = Client()
        env = {"ALEX_ASSET_STORAGE_BACKEND":"s3","ALEX_S3_BUCKET":"private-bucket",
               "ALEX_S3_ACCESS_KEY_ID":"test","ALEX_S3_SECRET_ACCESS_KEY":"test",
               "ALEX_S3_REGION":"auto","ALEX_S3_ENDPOINT_URL":"https://objects.example.invalid"}
        with patch.dict("os.environ", env, clear=True), patch("asset_storage._client", return_value=client):
            stored = asset_storage.put("asset-2", b"private-bytes", "image/png", "digest")
            raw = asset_storage.get(stored["backend"], stored["object_key"], None)
            asset_storage.delete(stored["backend"], stored["object_key"])
        self.assertEqual(stored["backend"], "s3")
        self.assertIsNone(stored["content"])
        self.assertTrue(stored["object_key"].startswith("alex-core/private-assets/"))
        self.assertEqual(raw, b"private-bytes")
        self.assertEqual(client.put["ACL"] if "ACL" in client.put else None, None)
        self.assertEqual(client.deleted["Bucket"], "private-bucket")


if __name__ == "__main__":
    unittest.main()
