"""Shared query and classification helpers for Account Takeover detection rules."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.login_event import LoginEvent


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive or offset-aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_target_login_event(
    db: Session,
    *,
    customer_id: uuid.UUID,
    login_event_id: uuid.UUID | None = None,
    prefer_success: bool = False,
) -> LoginEvent | None:
    """Fetch a specific login event or the customer's latest relevant login event."""
    if login_event_id is not None:
        return db.scalar(
            select(LoginEvent).where(
                LoginEvent.id == login_event_id,
                LoginEvent.customer_id == customer_id,
            )
        )

    if prefer_success:
        latest_success = db.scalar(
            select(LoginEvent)
            .where(
                LoginEvent.customer_id == customer_id,
                LoginEvent.authentication_status == "SUCCESS",
            )
            .order_by(LoginEvent.event_timestamp.desc(), LoginEvent.created_at.desc())
            .limit(1)
        )
        if latest_success is not None:
            return latest_success

    return db.scalar(
        select(LoginEvent)
        .where(LoginEvent.customer_id == customer_id)
        .order_by(LoginEvent.event_timestamp.desc(), LoginEvent.created_at.desc())
        .limit(1)
    )


def get_prior_success_logins(
    db: Session,
    *,
    customer_id: uuid.UUID,
    before_timestamp: datetime,
    exclude_login_id: uuid.UUID | None = None,
    since_timestamp: datetime | None = None,
) -> list[LoginEvent]:
    """Return prior SUCCESS login events for a customer before a given timestamp."""
    stmt = select(LoginEvent).where(
        LoginEvent.customer_id == customer_id,
        LoginEvent.authentication_status == "SUCCESS",
        LoginEvent.event_timestamp < before_timestamp,
    )
    if exclude_login_id is not None:
        stmt = stmt.where(LoginEvent.id != exclude_login_id)
    if since_timestamp is not None:
        stmt = stmt.where(LoginEvent.event_timestamp >= since_timestamp)
    stmt = stmt.order_by(LoginEvent.event_timestamp.desc())
    return list(db.scalars(stmt).all())


def classify_login_suspicion(
    db: Session,
    login: LoginEvent,
) -> list[str]:
    """Return deterministic suspicion reasons for a SUCCESS login event, if any."""
    reasons: list[str] = []

    if login.device_id is None:
        reasons.append("missing_device")
    else:
        device = db.get(Device, login.device_id)
        if device is None:
            reasons.append("unknown_device")
        elif not device.is_trusted:
            reasons.append("untrusted_device")

    prior_logins = get_prior_success_logins(
        db,
        customer_id=login.customer_id,
        before_timestamp=login.event_timestamp,
        exclude_login_id=login.id,
    )
    if login.device_id is not None and prior_logins:
        seen_devices = {item.device_id for item in prior_logins if item.device_id is not None}
        if login.device_id not in seen_devices:
            reasons.append("unseen_device")

    if prior_logins:
        seen_ips = {item.ip_address for item in prior_logins}
        if login.ip_address not in seen_ips:
            reasons.append("unfamiliar_ip")

        seen_countries = {item.country_code for item in prior_logins}
        if login.country_code not in seen_countries:
            reasons.append("unfamiliar_country")

    return reasons
