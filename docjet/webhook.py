"""webhook.py — verify_webhook_signature for the DocJet Python SDK.

Inverts the server's buildSignatureHeader (src/delivery/webhook.ts lines 83-87) EXACTLY:

    signed payload: f"{t}.{raw_body}"
    algorithm:      HMAC-SHA256
    header format:  "t=<unixSeconds>,v1=<hexHmac>"
    header name on the wire: X-DocJet-Signature

Security properties (threat register T-05-13 / T-05-14 / T-05-15):
    - Constant-time comparison via hmac.compare_digest (plain ``==`` is forbidden)
    - 300s replay window by default (5-minute tolerance)
    - Malformed headers return False — this function never raises
"""

import hashlib
import hmac
import time

__all__ = ["verify_webhook_signature"]


def verify_webhook_signature(
    raw_body: str,
    header_value: str,
    secret: str,
    tolerance_seconds: int = 300,
) -> bool:
    """Verify a DocJet ``X-DocJet-Signature`` webhook header.

    Args:
        raw_body: Raw request body string BEFORE any JSON parsing.
        header_value: Value of the ``X-DocJet-Signature`` header (``t=...,v1=...``).
        secret: Per-key webhook signing secret (``GET /v1/keys/webhook-secret``).
        tolerance_seconds: Maximum age of the signature in seconds (default: 300).

    Returns:
        True if the signature is valid and within the tolerance window.
    """
    parts = dict(p.split("=", 1) for p in header_value.split(",") if "=" in p)
    t = parts.get("t")
    v1 = parts.get("v1")
    if not t or not v1:
        return False

    # Validate the timestamp is a real positive integer (malformed -> False, never raise)
    try:
        timestamp = int(t)
    except ValueError:
        return False
    if timestamp <= 0:
        return False

    # Replay protection (T-05-14) — reject signatures older than tolerance_seconds
    if abs(time.time() - timestamp) > tolerance_seconds:
        return False

    # Recompute HMAC — must match the server's buildSignatureHeader exactly:
    # hmac_sha256_hex(f"{t}.{raw_body}", secret)
    expected = hmac.new(
        secret.encode(), f"{timestamp}.{raw_body}".encode(), hashlib.sha256
    ).hexdigest()

    # Constant-time comparison (T-05-15). Compared as bytes so a non-ASCII v1
    # returns False instead of raising TypeError.
    return hmac.compare_digest(expected.encode(), v1.encode())
