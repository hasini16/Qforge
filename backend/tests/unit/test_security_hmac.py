"""Unit tests for HMAC-SHA256 webhook signing and replay protection."""

from app.core.security import (
    generate_api_key,
    hash_api_key,
    hash_password,
    sign_webhook_payload,
    verify_password,
    verify_webhook_signature,
)


def test_password_hashing_roundtrip() -> None:
    hashed = hash_password("s3cr3t-pass!")
    assert verify_password("s3cr3t-pass!", hashed)
    assert not verify_password("wrong-pass!", hashed)


def test_api_key_generation_and_hash() -> None:
    raw, digest, prefix = generate_api_key()
    assert raw.startswith("qf_live_")
    assert raw.startswith(prefix)
    assert hash_api_key(raw) == digest


def test_hmac_signature_valid_and_tamper_detection() -> None:
    secret = "whsec_test_secret"
    body = b'{"event":"payment.succeeded"}'
    sig, ts = sign_webhook_payload(secret, body, timestamp=1700000000)

    assert sig.startswith("v1=")
    assert verify_webhook_signature(secret, body, ts, sig, tolerance_seconds=300, now=1700000100)
    # Tampered body
    assert not verify_webhook_signature(
        secret, b'{"event":"payment.refunded"}', ts, sig, tolerance_seconds=300, now=1700000100
    )
    # Wrong secret
    assert not verify_webhook_signature(
        "whsec_other", body, ts, sig, tolerance_seconds=300, now=1700000100
    )
    # Expired replay window
    assert not verify_webhook_signature(
        secret, body, ts, sig, tolerance_seconds=300, now=1700000500
    )
