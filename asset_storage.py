"""Storage adapter for private visual assets.

PostgreSQL BYTEA remains the default persistent backend. S3-compatible storage
(AWS S3, Cloudflare R2, MinIO) is optional and never exposes public URLs.
"""
import os


def status():
    backend = os.environ.get("ALEX_ASSET_STORAGE_BACKEND", "postgres").strip().lower()
    required = ["ALEX_S3_BUCKET", "ALEX_S3_ACCESS_KEY_ID", "ALEX_S3_SECRET_ACCESS_KEY"]
    configured = all(os.environ.get(key, "").strip() for key in required)
    endpoint = os.environ.get("ALEX_S3_ENDPOINT_URL", "").strip()
    return {"backend": backend if backend in ("postgres", "s3") else "postgres",
            "s3_configured": configured, "endpoint_configured": bool(endpoint),
            "required_variables": required,
            "optional_variables": ["ALEX_S3_REGION", "ALEX_S3_ENDPOINT_URL"]}


def _client():
    info = status()
    if not info["s3_configured"]:
        raise RuntimeError("S3 exige bucket, access key e secret key.")
    try:
        import boto3
        return boto3.client("s3",
            endpoint_url=os.environ.get("ALEX_S3_ENDPOINT_URL", "").strip() or None,
            region_name=os.environ.get("ALEX_S3_REGION", "us-east-1").strip(),
            aws_access_key_id=os.environ["ALEX_S3_ACCESS_KEY_ID"],
            aws_secret_access_key=os.environ["ALEX_S3_SECRET_ACCESS_KEY"])
    except Exception as exc:
        raise RuntimeError("Não foi possível inicializar o cliente S3: " + type(exc).__name__) from None


def object_key(asset_id):
    return "alex-core/private-assets/" + str(asset_id)[:100]


def put(asset_id, data, mime_type, sha256):
    backend = os.environ.get("ALEX_ASSET_STORAGE_BACKEND", "postgres").strip().lower()
    if backend != "s3":
        return {"backend": "postgres", "object_key": None, "content": bytes(data)}
    key = object_key(asset_id)
    client = _client()
    client.put_object(Bucket=os.environ["ALEX_S3_BUCKET"], Key=key, Body=bytes(data),
                      ContentType=mime_type, Metadata={"sha256": sha256})
    return {"backend": "s3", "object_key": key, "content": None}


def get(backend, key, content):
    if backend != "s3":
        return bytes(content or b"")
    if not key:
        raise RuntimeError("Asset S3 sem object key.")
    response = _client().get_object(Bucket=os.environ["ALEX_S3_BUCKET"], Key=key)
    return response["Body"].read()


def delete(backend, key):
    if backend != "s3":
        return True
    if not key:
        return False
    _client().delete_object(Bucket=os.environ["ALEX_S3_BUCKET"], Key=key)
    return True
