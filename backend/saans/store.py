"""Tiny JSON store: S3 when BUCKET is set (Lambda), a local folder otherwise."""
import gzip, json, os
from pathlib import Path

BUCKET = os.environ.get("BUCKET")
LOCAL = Path(os.environ.get("SAANS_LOCAL", Path(__file__).resolve().parents[2] / ".localstore"))
_s3 = None


def _client():
    global _s3
    if _s3 is None:
        import boto3
        _s3 = boto3.client("s3")
    return _s3


def put(key: str, obj, public_cache: int | None = None):
    body = gzip.compress(json.dumps(obj, separators=(",", ":")).encode())
    if BUCKET:
        extra = {"CacheControl": f"public, max-age={public_cache}"} if public_cache else {}
        _client().put_object(Bucket=BUCKET, Key=key, Body=body, ContentType="application/json",
                             ContentEncoding="gzip", **extra)
    else:
        p = LOCAL / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)


def get(key: str, default=None):
    try:
        if BUCKET:
            b = _client().get_object(Bucket=BUCKET, Key=key)["Body"].read()
        else:
            b = (LOCAL / key).read_bytes()
        try:
            b = gzip.decompress(b)
        except OSError:
            pass
        return json.loads(b)
    except Exception:
        return default
