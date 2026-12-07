"""Deterministic, explainable rule-based risk scoring engine."""

import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any, Literal

from app.detection.base import RuleEvaluationResult
from app.risk_scoring.schemas import (
    RiskScoringConfigData,
    RiskScoringResult,
    RuleContribution,
)

DEFAULT_RULE_WEIGHT = 25
CATEGORIES: tuple[Literal["TRANSACTION", "ACCOUNT_TAKEOVER"], ...] = (
    "TRANSACTION",
    "ACCOUNT_TAKEOVER",
)


class RiskScoringEngine:
    """Computes a deterministic, explainable 0-100 risk score for a customer."""

    def score(
        self,
        customer_id: uuid.UUID,
        detection_results: Sequence[RuleEvaluationResult],
        correlation_results: Sequence[Any] = (),
        rule_weights: dict[str, int] | None = None,
        config: RiskScoringConfigData | None = None,
        evaluated_at: datetime | None = None,
    ) -> RiskScoringResult:
        """Aggregate matched rules and correlation patterns into a 0-100 risk assessment."""
        cfg = config or RiskScoringConfigData()
        weights_map = rule_weights or {}
        timestamp = evaluated_at or datetime.now(timezone.utc)

        deduped_matched = self._deduplicate_matched_rules(detection_results)
        contributions: list[RuleContribution] = []
        category_subtotals: dict[str, int] = {}
        category_raw_totals: dict[str, int] = {}
        category_counts: dict[str, int] = {}

        for category in CATEGORIES:
            cat_rules = [r for r in deduped_matched if r.rule_category == category]
            category_counts[category] = len(cat_rules)
            cat_contributions, raw_sum, capped_sum = self._score_category(
                cat_rules, weights_map, cfg
            )
            contributions.extend(cat_contributions)
            category_raw_totals[category] = raw_sum
            category_subtotals[category] = capped_sum

        synergy_bonus = (
            cfg.cross_category_bonus
            if category_counts["TRANSACTION"] >= 1
            and category_counts["ACCOUNT_TAKEOVER"] >= 1
            else 0
        )

        matched_patterns = self._extract_matched_patterns(correlation_results)
        correlation_contribution = min(
            len(matched_patterns) * cfg.correlation_bonus_per_pattern,
            cfg.correlation_bonus_cap,
        )

        raw_total = (
            category_subtotals["TRANSACTION"]
            + category_subtotals["ACCOUNT_TAKEOVER"]
            + synergy_bonus
            + correlation_contribution
        )
        overall_score = min(100, max(0, raw_total))
        risk_level = self._classify_risk_level(overall_score, cfg)

        explanation = self._build_explanation(
            overall_score=overall_score,
            risk_level=risk_level,
            contributions=contributions,
            category_subtotals=category_subtotals,
            category_raw_totals=category_raw_totals,
            category_cap=cfg.category_cap,
            synergy_bonus=synergy_bonus,
            correlation_contribution=correlation_contribution,
            matched_patterns=matched_patterns,
        )

        return RiskScoringResult(
            customer_id=customer_id,
            overall_score=overall_score,
            risk_level=risk_level,
            contributing_rule_codes=[c.rule_code for c in contributions],
            rule_contributions=contributions,
            correlation_contribution=correlation_contribution,
            matched_correlation_patterns=matched_patterns,
            explanation=explanation,
            evaluated_at=timestamp,
        )

    @staticmethod
    def _deduplicate_matched_rules(
        detection_results: Sequence[RuleEvaluationResult],
    ) -> list[RuleEvaluationResult]:
        """Filter to matched rules and deduplicate by rule_code in deterministic order."""
        seen: dict[str, RuleEvaluationResult] = {}
        for result in detection_results:
            if result.matched and result.rule_code not in seen:
                seen[result.rule_code] = result
        return list(seen.values())

    @staticmethod
    def _effective_weight(
        rule_code: str,
        rule_weights: dict[str, int],
        cfg: RiskScoringConfigData,
    ) -> int:
        """Resolve effective rule weight from config overrides, rule weights, or default."""
        raw_weight = cfg.rule_weight_overrides.get(
            rule_code, rule_weights.get(rule_code, DEFAULT_RULE_WEIGHT)
        )
        return max(0, min(100, int(raw_weight)))

    def _score_category(
        self,
        rules: list[RuleEvaluationResult],
        rule_weights: dict[str, int],
        cfg: RiskScoringConfigData,
    ) -> tuple[list[RuleContribution], int, int]:
        """Sort category rules, apply diminishing returns, and cap category subtotal."""
        weighted = [
            (self._effective_weight(r.rule_code, rule_weights, cfg), r) for r in rules
        ]
        weighted.sort(key=lambda item: (-item[0], item[1].rule_code))

        contributions: list[RuleContribution] = []
        raw_sum = 0
        for idx, (weight, result) in enumerate(weighted):
            multiplier = cfg.diminishing_factor**idx
            contribution = round(weight * multiplier)
            raw_sum += contribution
            contributions.append(
                RuleContribution(
                    rule_code=result.rule_code,
                    rule_category=result.rule_category,
                    base_weight=weight,
                    multiplier=round(multiplier, 4),
                    contribution=contribution,
                    reason=result.explanation,
                )
            )

        capped_sum = min(raw_sum, cfg.category_cap)
        return contributions, raw_sum, capped_sum

    @staticmethod
    def _extract_matched_patterns(correlation_results: Sequence[Any]) -> list[str]:
        """Extract deduplicated pattern names/codes for matched correlation results."""
        patterns: list[str] = []
        for item in correlation_results:
            if not bool(getattr(item, "matched", True)):
                continue
            pattern_id = (
                getattr(item, "pattern_code", None)
                or getattr(item, "pattern_name", None)
                or getattr(item, "name", None)
                or str(item)
            )
            patterns.append(str(pattern_id))
        return list(dict.fromkeys(patterns))

    @staticmethod
    def _classify_risk_level(
        score: int, cfg: RiskScoringConfigData
    ) -> Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]:
        """Map a 0-100 risk score to a configured risk level."""
        if score <= cfg.low_max:
            return "LOW"
        if score <= cfg.medium_max:
            return "MEDIUM"
        if score <= cfg.high_max:
            return "HIGH"
        return "CRITICAL"

    @staticmethod
    def _build_explanation(
        *,
        overall_score: int,
        risk_level: str,
        contributions: list[RuleContribution],
        category_subtotals: dict[str, int],
        category_raw_totals: dict[str, int],
        category_cap: int,
        synergy_bonus: int,
        correlation_contribution: int,
        matched_patterns: list[str],
    ) -> str:
        """Build a concise, human-readable summary of the risk score calculation."""
        if not contributions and not matched_patterns:
            return (
                "No detection rules or correlation patterns matched; "
                f"overall risk score is {overall_score}/100 ({risk_level})."
            )

        parts: list[str] = [
            f"Overall risk score is {overall_score}/100 ({risk_level})."
        ]

        cat_summaries: list[str] = []
        for cat in CATEGORIES:
            subtotal = category_subtotals[cat]
            raw = category_raw_totals[cat]
            if raw > category_cap:
                cat_summaries.append(f"{cat}: {subtotal} (capped from {raw})")
            elif subtotal > 0:
                cat_summaries.append(f"{cat}: {subtotal}")
        if cat_summaries:
            parts.append("Category subtotals: " + ", ".join(cat_summaries) + ".")

        if synergy_bonus > 0:
            parts.append(
                f"Cross-category synergy bonus: +{synergy_bonus} "
                "(both TRANSACTION and ACCOUNT_TAKEOVER rules matched)."
            )

        if correlation_contribution > 0:
            parts.append(
                f"Correlation bonus: +{correlation_contribution} from "
                f"{len(matched_patterns)} pattern(s) ({', '.join(matched_patterns)})."
            )

        if contributions:
            top_rules = ", ".join(
                f"{c.rule_code} (+{c.contribution})" for c in contributions
            )
            parts.append(f"Matched rules ({len(contributions)}): {top_rules}.")

        return " ".join(parts)
