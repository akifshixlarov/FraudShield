"""Transaction fraud detection rule implementations."""

from app.detection.transaction.rules.card_testing import CardTestingRule
from app.detection.transaction.rules.geo_anomaly import GeoAnomalyRule
from app.detection.transaction.rules.high_amount_deviation import HighAmountDeviationRule
from app.detection.transaction.rules.new_beneficiary import NewBeneficiaryRule
from app.detection.transaction.rules.repeated_declines import RepeatedDeclinesRule
from app.detection.transaction.rules.unusual_merchant_activity import UnusualMerchantActivityRule
from app.detection.transaction.rules.velocity import VelocityRule

ALL_TRANSACTION_RULES = (
    HighAmountDeviationRule(),
    VelocityRule(),
    CardTestingRule(),
    NewBeneficiaryRule(),
    GeoAnomalyRule(),
    RepeatedDeclinesRule(),
    UnusualMerchantActivityRule(),
)

__all__ = [
    "ALL_TRANSACTION_RULES",
    "CardTestingRule",
    "GeoAnomalyRule",
    "HighAmountDeviationRule",
    "NewBeneficiaryRule",
    "RepeatedDeclinesRule",
    "UnusualMerchantActivityRule",
    "VelocityRule",
]
