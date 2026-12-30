"""Unit tests for SSRF protection."""

import pytest

from app.core.ssrf import UnsafeWebhookURLError, validate_webhook_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/hook",
        "http://localhost/hook",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.10/admin",
        "ftp://example.com/file",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://user:pass@8.8.8.8/hook",
    ],
)
def test_blocks_unsafe_urls_when_strict(url: str) -> None:
    with pytest.raises(UnsafeWebhookURLError):
        validate_webhook_url(url, allow_private=False)


def test_allows_public_ip_and_dev_override() -> None:
    assert validate_webhook_url("https://93.184.216.34/webhook", allow_private=False)
    assert validate_webhook_url("http://127.0.0.1:8001/webhook/ok", allow_private=True)
