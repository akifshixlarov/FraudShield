"""Correlation pattern implementations."""

from app.correlation.base import BaseCorrelationPattern
from app.correlation.patterns.ato_activity import AccountTakeoverActivityPattern
from app.correlation.patterns.login_to_transfer import SuspiciousLoginToTransferPattern
from app.correlation.patterns.transaction_fraud_pattern import TransactionFraudPattern

ALL_CORRELATION_PATTERNS: tuple[BaseCorrelationPattern, ...] = (
    SuspiciousLoginToTransferPattern(),
    TransactionFraudPattern(),
    AccountTakeoverActivityPattern(),
)

__all__ = [
    "ALL_CORRELATION_PATTERNS",
    "AccountTakeoverActivityPattern",
    "SuspiciousLoginToTransferPattern",
    "TransactionFraudPattern",
]
