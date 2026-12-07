"""Account Takeover (ATO) detection rules."""

from app.detection.account_takeover.rules.failed_login_burst import FailedLoginBurstRule
from app.detection.account_takeover.rules.geo_anomaly import GeoAnomalyRule
from app.detection.account_takeover.rules.high_value_transfer_after_new_login import (
    HighValueTransferAfterNewLoginRule,
)
from app.detection.account_takeover.rules.new_beneficiary_after_login import (
    NewBeneficiaryAfterLoginRule,
)
from app.detection.account_takeover.rules.new_device import NewDeviceRule
from app.detection.account_takeover.rules.new_ip import NewIPRule
from app.detection.account_takeover.rules.password_change import PasswordChangeActivityRule
from app.detection.base import BaseDetectionRule

ALL_ATO_RULES: tuple[type[BaseDetectionRule], ...] = (
    NewDeviceRule,
    NewIPRule,
    FailedLoginBurstRule,
    GeoAnomalyRule,
    PasswordChangeActivityRule,
    NewBeneficiaryAfterLoginRule,
    HighValueTransferAfterNewLoginRule,
)

__all__ = [
    "ALL_ATO_RULES",
    "FailedLoginBurstRule",
    "GeoAnomalyRule",
    "HighValueTransferAfterNewLoginRule",
    "NewBeneficiaryAfterLoginRule",
    "NewDeviceRule",
    "NewIPRule",
    "PasswordChangeActivityRule",
]
