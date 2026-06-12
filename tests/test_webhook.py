"""Tests for docjet.webhook.verify_webhook_signature.

The signature is built INLINE here, mirroring the server's buildSignatureHeader
(src/delivery/webhook.ts lines 83-87) EXACTLY:

    t  = floor(now_seconds)
    v1 = hmac_sha256_hex(f"{t}.{raw_body}", secret)
    header value = f"t={t},v1={v1}"     (wire header: X-DocJet-Signature)

verify_webhook_signature must be the exact inverse: valid round-trip -> True,
tampered / expired / malformed -> False (never raise).
"""

import hashlib
import hmac
import time

from docjet import verify_webhook_signature

SECRET = "whsec_test_secret_123"
RAW_BODY = '{"job_id":"j_123","status":"succeeded","url":"https://api.docjet.dev/dl/x.pdf"}'


def build_signature_header(raw_body: str, secret: str, now_seconds: int | None = None) -> str:
    """Python mirror of the server's buildSignatureHeader (webhook.ts:83-87)."""
    t = now_seconds if now_seconds is not None else int(time.time())
    v1 = hmac.new(secret.encode(), f"{t}.{raw_body}".encode(), hashlib.sha256).hexdigest()
    return f"t={t},v1={v1}"


# ── Valid round-trip ─────────────────────────────────────────────────────────


def test_valid_signature_round_trips():
    header = build_signature_header(RAW_BODY, SECRET)
    assert verify_webhook_signature(RAW_BODY, header, SECRET) is True


def test_within_custom_tolerance_accepted():
    # 400s old is outside the default 300s window but inside an explicit 600s one
    old_t = int(time.time()) - 400
    header = build_signature_header(RAW_BODY, SECRET, now_seconds=old_t)
    assert verify_webhook_signature(RAW_BODY, header, SECRET, tolerance_seconds=600) is True


# ── Tampering ────────────────────────────────────────────────────────────────


def test_tampered_v1_rejected():
    header = build_signature_header(RAW_BODY, SECRET)
    last = header[-1]
    flipped = "0" if last != "0" else "1"
    assert verify_webhook_signature(RAW_BODY, header[:-1] + flipped, SECRET) is False


def test_tampered_body_rejected():
    header = build_signature_header(RAW_BODY, SECRET)
    tampered_body = RAW_BODY.replace("succeeded", "failed")
    assert verify_webhook_signature(tampered_body, header, SECRET) is False


def test_wrong_secret_rejected():
    header = build_signature_header(RAW_BODY, "whsec_other_secret")
    assert verify_webhook_signature(RAW_BODY, header, SECRET) is False


# ── Replay window (T-05-14: 300s default tolerance) ─────────────────────────


def test_expired_signature_rejected():
    old_t = int(time.time()) - 301
    header = build_signature_header(RAW_BODY, SECRET, now_seconds=old_t)
    assert verify_webhook_signature(RAW_BODY, header, SECRET) is False


def test_far_future_timestamp_rejected():
    future_t = int(time.time()) + 301
    header = build_signature_header(RAW_BODY, SECRET, now_seconds=future_t)
    assert verify_webhook_signature(RAW_BODY, header, SECRET) is False


# ── Malformed headers (must return False, never raise) ──────────────────────


def test_malformed_missing_v1():
    assert verify_webhook_signature(RAW_BODY, "t=1234567890", SECRET) is False


def test_malformed_missing_t():
    assert verify_webhook_signature(RAW_BODY, "v1=deadbeef", SECRET) is False


def test_malformed_garbage():
    assert verify_webhook_signature(RAW_BODY, "total garbage", SECRET) is False


def test_malformed_empty():
    assert verify_webhook_signature(RAW_BODY, "", SECRET) is False


def test_malformed_non_numeric_timestamp():
    assert verify_webhook_signature(RAW_BODY, "t=abc,v1=deadbeef", SECRET) is False


def test_malformed_non_ascii_v1():
    # Non-ASCII v1 must not raise (hmac.compare_digest(str, str) would TypeError)
    assert verify_webhook_signature(RAW_BODY, "t=1234567890,v1=déadbeef", SECRET) is False
