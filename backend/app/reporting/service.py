"""Phase 6 Automated Reporting service (JSON, CSV, PDF)."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.analytics.service import AnalyticsService
from app.models.user import User
from app.operations.service import OperationalMetricsService
from app.reporting.pdf_builder import build_simple_pdf
from app.reporting.schemas import ReportPeriod, ReportSummaryOut

_PERIOD_DAYS: dict[ReportPeriod, int] = {
    "DAILY": 1,
    "WEEKLY": 7,
    "MONTHLY": 30,
}
_MAX_WINDOW_DAYS = 366
_FORMULA_PREFIXES: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")


class ReportValidationError(ValueError):
    """Raised when reporting parameters or date windows are invalid."""


def _normalize_utc(dt: datetime) -> datetime:
    """Normalize a datetime to UTC, treating naive datetimes as UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_dt(dt: datetime) -> str:
    """Format a datetime as ISO-8601 UTC string."""
    return _normalize_utc(dt).isoformat()


def _format_minutes(value: float | None) -> str:
    """Format an optional minute duration for CSV/PDF output."""
    return f"{value:.2f}" if value is not None else "N/A"


class ReportingService:
    """Service for generating structured fraud reports and exporting them to CSV or PDF."""

    @staticmethod
    def resolve_period_window(
        period: ReportPeriod,
        start_date: datetime | None,
        end_date: datetime | None,
    ) -> tuple[datetime, datetime]:
        """Resolve and validate the UTC reporting window for DAILY, WEEKLY, or MONTHLY reports."""
        if period not in _PERIOD_DAYS:
            raise ReportValidationError(f"Unsupported reporting period: {period}")

        duration = timedelta(days=_PERIOD_DAYS[period])
        now = datetime.now(timezone.utc)

        if start_date is None and end_date is None:
            end_dt = now
            start_dt = end_dt - duration
        elif start_date is not None and end_date is None:
            start_dt = _normalize_utc(start_date)
            end_dt = start_dt + duration
        elif start_date is None and end_date is not None:
            end_dt = _normalize_utc(end_date)
            start_dt = end_dt - duration
        else:
            assert start_date is not None and end_date is not None
            start_dt = _normalize_utc(start_date)
            end_dt = _normalize_utc(end_date)

        if start_dt > end_dt:
            raise ReportValidationError("start_date must be less than or equal to end_date.")

        if (end_dt - start_dt) > timedelta(days=_MAX_WINDOW_DAYS):
            raise ReportValidationError(
                f"Reporting window cannot exceed {_MAX_WINDOW_DAYS} days."
            )

        return start_dt, end_dt

    @staticmethod
    def generate_report(
        db: Session,
        *,
        period: ReportPeriod,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        actor: User | None = None,
    ) -> ReportSummaryOut:
        """Generate a comprehensive report using AnalyticsService and OperationalMetricsService."""
        window_start, window_end = ReportingService.resolve_period_window(
            period, start_date, end_date
        )

        fraud_analytics = AnalyticsService.get_fraud_analytics(
            db, start_date=window_start, end_date=window_end
        )
        ato_analytics = AnalyticsService.get_ato_analytics(
            db, start_date=window_start, end_date=window_end
        )
        risk_analytics = AnalyticsService.get_risk_analytics(
            db, start_date=window_start, end_date=window_end
        )
        false_positive_analytics = AnalyticsService.get_false_positive_analytics(
            db, start_date=window_start, end_date=window_end
        )
        rule_effectiveness = AnalyticsService.get_rule_effectiveness(
            db, start_date=window_start, end_date=window_end
        )
        operational_metrics = OperationalMetricsService.get_metrics(
            db, start_date=window_start, end_date=window_end, actor=actor
        )

        explanations = [
            (
                f"Analyzed {fraud_analytics.total_transactions} transactions "
                f"({fraud_analytics.suspicious_transactions} suspicious, "
                f"{fraud_analytics.high_risk_transactions} high-risk) and "
                f"{fraud_analytics.transaction_fraud_alerts} transaction fraud alerts."
            ),
            (
                f"Recorded {ato_analytics.total_login_events} login events "
                f"({ato_analytics.failed_or_blocked_logins} failed/blocked, "
                f"{ato_analytics.untrusted_device_logins} from untrusted devices) and "
                f"{ato_analytics.ato_alerts} ATO alerts."
            ),
            (
                f"False positive rate is {false_positive_analytics.false_positive_rate_percent:.2f}% "
                f"({false_positive_analytics.resolved_false_positive_alerts} of "
                f"{false_positive_analytics.total_alerts} alerts linked to FALSE_POSITIVE cases)."
            ),
            (
                f"Operational backlog stands at {operational_metrics.alert_backlog} unresolved alerts "
                f"and {operational_metrics.open_and_unresolved_cases} open/unresolved cases."
            ),
            false_positive_analytics.formula_description,
        ]

        return ReportSummaryOut(
            reporting_period=period,
            start_date=window_start,
            end_date=window_end,
            generated_at=datetime.now(timezone.utc),
            fraud_analytics=fraud_analytics,
            ato_analytics=ato_analytics,
            risk_analytics=risk_analytics,
            false_positive_analytics=false_positive_analytics,
            rule_effectiveness=rule_effectiveness,
            operational_metrics=operational_metrics,
            explanations=explanations,
        )

    @staticmethod
    def sanitize_csv_cell(value: Any) -> str:
        """Neutralize CSV formula injection by prefixing dangerous leading characters with '."""
        if value is None:
            return ""
        text = str(value)
        if not text:
            return ""
        stripped = text.lstrip(" \t\r\n\v\f")
        if text.startswith(_FORMULA_PREFIXES) or stripped.startswith(_FORMULA_PREFIXES):
            return f"'{text}"
        return text

    @staticmethod
    def export_csv(report: ReportSummaryOut) -> bytes:
        """Export a ReportSummaryOut to UTF-8 CSV bytes with formula-injection neutralization."""
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)

        def write_row(*cells: Any) -> None:
            writer.writerow([ReportingService.sanitize_csv_cell(cell) for cell in cells])

        # Section 1: Report Metadata
        write_row("Report Metadata")
        write_row("Field", "Value")
        write_row("reporting_period", report.reporting_period)
        write_row("start_date", _format_dt(report.start_date))
        write_row("end_date", _format_dt(report.end_date))
        write_row("generated_at", _format_dt(report.generated_at))
        write_row()

        # Section 2: Transaction & ATO Summary
        write_row("Transaction & ATO Summary")
        write_row("Metric", "Value")
        write_row("total_transactions", report.fraud_analytics.total_transactions)
        write_row("suspicious_transactions", report.fraud_analytics.suspicious_transactions)
        write_row("transaction_fraud_alerts", report.fraud_analytics.transaction_fraud_alerts)
        write_row("high_risk_transactions", report.fraud_analytics.high_risk_transactions)
        for bucket in report.fraud_analytics.transactions_by_status:
            write_row(f"transactions_by_status:{bucket.label}", bucket.count)
        write_row("total_login_events", report.ato_analytics.total_login_events)
        write_row("failed_or_blocked_logins", report.ato_analytics.failed_or_blocked_logins)
        write_row("ato_alerts", report.ato_analytics.ato_alerts)
        write_row("untrusted_device_logins", report.ato_analytics.untrusted_device_logins)
        write_row("password_change_events", report.ato_analytics.password_change_events)
        write_row()

        # Section 3: Risk Distribution
        write_row("Risk Distribution")
        write_row("Category", "Label", "Count")
        for bucket in report.risk_analytics.alerts_by_risk_level:
            write_row("alerts_by_risk_level", bucket.label, bucket.count)
        for bucket in report.risk_analytics.risk_score_distribution:
            write_row("risk_score_distribution", bucket.label, bucket.count)
        for item in report.risk_analytics.risk_level_vs_case_outcome:
            write_row(
                "risk_level_vs_case_outcome",
                f"{item.risk_level}:{item.resolution_outcome}",
                item.count,
            )
        write_row()

        # Section 4: False Positive Analysis
        write_row("False Positive Analysis")
        write_row("Metric", "Value")
        write_row("total_alerts", report.false_positive_analytics.total_alerts)
        write_row(
            "resolved_false_positive_alerts",
            report.false_positive_analytics.resolved_false_positive_alerts,
        )
        write_row(
            "false_positive_rate_percent",
            f"{report.false_positive_analytics.false_positive_rate_percent:.2f}",
        )
        write_row("formula_description", report.false_positive_analytics.formula_description)
        if report.false_positive_analytics.by_rule:
            write_row(
                "rule_code",
                "rule_name",
                "alert_count",
                "false_positive_count",
                "false_positive_rate_percent",
            )
            for stat in report.false_positive_analytics.by_rule:
                write_row(
                    stat.rule_code,
                    stat.rule_name,
                    stat.alert_count,
                    stat.false_positive_count,
                    f"{stat.false_positive_rate_percent:.2f}",
                )
        write_row()

        # Section 5: Rule Effectiveness
        write_row("Rule Effectiveness")
        write_row("total_rules", report.rule_effectiveness.total_rules)
        write_row(
            "rule_code",
            "rule_name",
            "rule_category",
            "is_enabled",
            "alert_count",
            "linked_case_count",
            "confirmed_fraud_count",
            "false_positive_count",
        )
        for rule in report.rule_effectiveness.rules:
            write_row(
                rule.rule_code,
                rule.rule_name,
                rule.rule_category,
                rule.is_enabled,
                rule.alert_count,
                rule.linked_case_count,
                rule.confirmed_fraud_count,
                rule.false_positive_count,
            )
        write_row()

        # Section 6: Operational Metrics
        write_row("Operational Metrics")
        write_row("Metric", "Value")
        write_row(
            "average_alert_ack_minutes",
            _format_minutes(report.operational_metrics.average_alert_ack_minutes),
        )
        write_row(
            "average_alert_resolve_minutes",
            _format_minutes(report.operational_metrics.average_alert_resolve_minutes),
        )
        write_row(
            "average_case_resolve_minutes",
            _format_minutes(report.operational_metrics.average_case_resolve_minutes),
        )
        write_row(
            "open_and_unresolved_cases",
            report.operational_metrics.open_and_unresolved_cases,
        )
        write_row("alert_backlog", report.operational_metrics.alert_backlog)
        for bucket in report.operational_metrics.alerts_by_status:
            write_row(f"alerts_by_status:{bucket.label}", bucket.count)
        for bucket in report.operational_metrics.cases_by_status:
            write_row(f"cases_by_status:{bucket.label}", bucket.count)
        if report.operational_metrics.analyst_workload:
            write_row("analyst_id", "username", "active_cases", "resolved_cases")
            for analyst in report.operational_metrics.analyst_workload:
                write_row(
                    str(analyst.analyst_id),
                    analyst.username,
                    analyst.active_cases,
                    analyst.resolved_cases,
                )
        write_row()

        write_row("Explanations")
        for explanation in report.explanations:
            write_row(explanation)

        return buffer.getvalue().encode("utf-8")

    @staticmethod
    def export_pdf(report: ReportSummaryOut) -> bytes:
        """Export a ReportSummaryOut to a multi-page %PDF-1.4 document."""
        lines: list[str] = [
            "Report Metadata",
            f"  Reporting Period: {report.reporting_period}",
            f"  Window Start (UTC): {_format_dt(report.start_date)}",
            f"  Window End (UTC): {_format_dt(report.end_date)}",
            f"  Generated At (UTC): {_format_dt(report.generated_at)}",
            "",
            "Transaction & ATO Summary",
            f"  Total Transactions: {report.fraud_analytics.total_transactions}",
            f"  Suspicious Transactions: {report.fraud_analytics.suspicious_transactions}",
            f"  Transaction Fraud Alerts: {report.fraud_analytics.transaction_fraud_alerts}",
            f"  High-Risk Transactions: {report.fraud_analytics.high_risk_transactions}",
            f"  Total Login Events: {report.ato_analytics.total_login_events}",
            f"  Failed/Blocked Logins: {report.ato_analytics.failed_or_blocked_logins}",
            f"  ATO Alerts: {report.ato_analytics.ato_alerts}",
            f"  Untrusted Device Logins: {report.ato_analytics.untrusted_device_logins}",
            f"  Password Change Events: {report.ato_analytics.password_change_events}",
            "",
            "Risk Distribution",
        ]

        for bucket in report.risk_analytics.alerts_by_risk_level:
            lines.append(f"  Risk Level {bucket.label}: {bucket.count}")
        for bucket in report.risk_analytics.risk_score_distribution:
            lines.append(f"  Score Bucket {bucket.label}: {bucket.count}")
        for item in report.risk_analytics.risk_level_vs_case_outcome:
            lines.append(
                f"  Cross-Tab {item.risk_level} / {item.resolution_outcome}: {item.count}"
            )

        lines.extend(
            [
                "",
                "False Positive Analysis",
                f"  Total Alerts: {report.false_positive_analytics.total_alerts}",
                (
                    "  Resolved False Positive Alerts: "
                    f"{report.false_positive_analytics.resolved_false_positive_alerts}"
                ),
                (
                    "  False Positive Rate (%): "
                    f"{report.false_positive_analytics.false_positive_rate_percent:.2f}%"
                ),
                "",
                "Rule Effectiveness",
                f"  Total Configured Rules: {report.rule_effectiveness.total_rules}",
            ]
        )
        for rule in report.rule_effectiveness.rules:
            state = "ENABLED" if rule.is_enabled else "DISABLED"
            lines.append(
                f"  {rule.rule_code} ({rule.rule_category}, {state}): "
                f"alerts={rule.alert_count}, cases={rule.linked_case_count}, "
                f"confirmed={rule.confirmed_fraud_count}, fp={rule.false_positive_count}"
            )

        lines.extend(
            [
                "",
                "Operational Metrics",
                (
                    "  Avg Alert Ack (min): "
                    f"{_format_minutes(report.operational_metrics.average_alert_ack_minutes)}"
                ),
                (
                    "  Avg Alert Resolve (min): "
                    f"{_format_minutes(report.operational_metrics.average_alert_resolve_minutes)}"
                ),
                (
                    "  Avg Case Resolve (min): "
                    f"{_format_minutes(report.operational_metrics.average_case_resolve_minutes)}"
                ),
                (
                    "  Open & Unresolved Cases: "
                    f"{report.operational_metrics.open_and_unresolved_cases}"
                ),
                f"  Alert Backlog: {report.operational_metrics.alert_backlog}",
            ]
        )
        for analyst in report.operational_metrics.analyst_workload:
            lines.append(
                f"  Analyst {analyst.username}: active={analyst.active_cases}, "
                f"resolved={analyst.resolved_cases}"
            )

        lines.extend(["", "Explanations"])
        for explanation in report.explanations:
            lines.append(f"  - {explanation}")

        return build_simple_pdf(
            title=f"FraudShield {report.reporting_period} Report",
            lines=lines,
        )
