"""Central registry and parameter validation for all detection rules."""

from __future__ import annotations

from typing import Any

from app.detection.account_takeover.rules import ALL_ATO_RULES
from app.detection.base import BaseDetectionRule, InvalidRuleConfigError
from app.detection.transaction.rules import ALL_TRANSACTION_RULES

_ALL_RULE_INSTANCES: tuple[BaseDetectionRule, ...] = (
    *ALL_TRANSACTION_RULES,
    *(rule_cls() for rule_cls in ALL_ATO_RULES),
)

RULE_REGISTRY: dict[str, BaseDetectionRule] = {
    rule.rule_code: rule for rule in _ALL_RULE_INSTANCES
}


def get_registered_rule(rule_code: str) -> BaseDetectionRule | None:
    """Return the registered rule instance for a rule_code, or None if unregistered."""
    return RULE_REGISTRY.get(rule_code)


def validate_rule_parameters(
    rule_code: str,
    parameters: dict[str, Any] | None,
) -> dict[str, Any]:
    """Validate and resolve rule parameters against a registered rule's schema."""
    rule = get_registered_rule(rule_code)
    if rule is None:
        raise InvalidRuleConfigError(f"Rule '{rule_code}' is not registered.")
    return rule.resolve_parameters(parameters)
