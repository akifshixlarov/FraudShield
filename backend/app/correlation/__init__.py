"""Event correlation package for FraudShield Phase 3."""

from app.correlation.base import (
    BaseCorrelationPattern,
    CorrelationPatternResult,
    compute_correlation_fingerprint,
)
from app.correlation.engine import EventCorrelationEngine
from app.correlation.registry import (
    CORRELATION_PATTERN_REGISTRY,
    get_correlation_pattern,
    list_correlation_patterns,
)

__all__ = [
    "BaseCorrelationPattern",
    "CORRELATION_PATTERN_REGISTRY",
    "CorrelationPatternResult",
    "EventCorrelationEngine",
    "compute_correlation_fingerprint",
    "get_correlation_pattern",
    "list_correlation_patterns",
]
