"""Central registry for event correlation patterns."""

from __future__ import annotations

from app.correlation.base import BaseCorrelationPattern
from app.correlation.patterns import ALL_CORRELATION_PATTERNS

CORRELATION_PATTERN_REGISTRY: dict[str, BaseCorrelationPattern] = {
    pattern.pattern_code: pattern for pattern in ALL_CORRELATION_PATTERNS
}


def get_correlation_pattern(pattern_code: str) -> BaseCorrelationPattern | None:
    """Return a registered correlation pattern by pattern_code, or None."""
    return CORRELATION_PATTERN_REGISTRY.get(pattern_code)


def list_correlation_patterns() -> list[BaseCorrelationPattern]:
    """Return all registered correlation pattern instances in registration order."""
    return list(ALL_CORRELATION_PATTERNS)
