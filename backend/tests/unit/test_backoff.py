"""Unit tests for exponential backoff with full jitter."""

import random

import pytest

from app.core.backoff import calculate_backoff_seconds


def test_backoff_respects_bounds_and_cap() -> None:
    rng = random.Random(42)
    for attempt in range(1, 10):
        expected_cap = min(60.0, 2.0 * (2 ** (attempt - 1)))
        for _ in range(50):
            delay = calculate_backoff_seconds(
                attempt=attempt, base_seconds=2.0, max_seconds=60.0, rng=rng
            )
            assert 0.0 <= delay <= expected_cap


def test_backoff_jitter_produces_spread() -> None:
    rng = random.Random(7)
    samples = [calculate_backoff_seconds(4, base_seconds=2.0, max_seconds=100.0, rng=rng) for _ in range(100)]
    assert min(samples) < 4.0
    assert max(samples) > 10.0
    assert len(set(samples)) > 90


def test_backoff_rejects_invalid_attempt() -> None:
    with pytest.raises(ValueError):
        calculate_backoff_seconds(0)
