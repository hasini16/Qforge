"""Exponential backoff with full jitter for retry scheduling."""

import random


def calculate_backoff_seconds(
    attempt: int,
    base_seconds: float = 2.0,
    max_seconds: float = 300.0,
    rng: random.Random | None = None,
) -> float:
    """Compute retry delay using AWS-style exponential backoff with full jitter.

    Formula: ``uniform(0, min(max_seconds, base_seconds * (2 ** max(0, attempt - 1))))``
    """
    if attempt < 1:
        raise ValueError("attempt must be >= 1")
    cap = min(max_seconds, base_seconds * (2 ** (attempt - 1)))
    generator = rng if rng is not None else random
    return float(generator.uniform(0.0, cap))
