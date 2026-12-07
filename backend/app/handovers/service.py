"""Phase 6 Shift Handover service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.cases import CasePermissionError, ensure_case_access
from app.db.base import utc_now
from app.handovers import (
    HandoverNotFoundError,
    HandoverPermissionError,
    HandoverValidationError,
)
from app.handovers.schemas import HandoverCreateRequest, HandoverOut
from app.models.fraud_alert import FraudAlert
from app.models.fraud_case import FraudCase, InvestigationNote
from app.models.shift_handover import HandoverAlert, HandoverCase, ShiftHandover
from app.models.user import User, UserRole


def _normalize_utc(dt: datetime) -> datetime:
    """Normalize a datetime to UTC, treating naive datetimes as UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _dedupe_uuids(values: list[uuid.UUID]) -> list[uuid.UUID]:
    """Preserve order while removing duplicate UUIDs."""
    return list(dict.fromkeys(values))


def _generate_handover_reference() -> str:
    """Generate a unique human-readable shift handover reference."""
    date_part = utc_now().strftime("%Y%m%d")
    short_hex = uuid.uuid4().hex[:8].upper()
    return f"HO-{date_part}-{short_hex}"


def _to_handover_out(handover: ShiftHandover) -> HandoverOut:
    """Map a ShiftHandover ORM instance (with loaded links) to HandoverOut."""
    return HandoverOut(
        id=handover.id,
        handover_reference=handover.handover_reference,
        outgoing_analyst_id=handover.outgoing_analyst_id,
        incoming_analyst_id=handover.incoming_analyst_id,
        shift_start=handover.shift_start,
        shift_end=handover.shift_end,
        summary=handover.summary,
        critical_incidents_summary=handover.critical_incidents_summary,
        outstanding_actions=handover.outstanding_actions,
        important_note_ids=[uuid.UUID(str(nid)) for nid in (handover.important_note_ids or [])],
        alert_ids=[link.alert_id for link in handover.alerts],
        case_ids=[link.case_id for link in handover.cases],
        created_at=handover.created_at,
    )


class HandoverService:
    """Service for creating and reading immutable analyst shift handovers."""

    @staticmethod
    def create_handover(
        db: Session,
        *,
        actor: User,
        payload: HandoverCreateRequest,
    ) -> HandoverOut:
        """Create a shift handover after validating window, incoming analyst, and linked entities.

        Never modifies any linked FraudAlert or FraudCase status.
        """
        shift_start = _normalize_utc(payload.shift_start)
        shift_end = _normalize_utc(payload.shift_end)
        if shift_end <= shift_start:
            raise HandoverValidationError("shift_end must be strictly after shift_start.")

        summary = payload.summary.strip()
        if len(summary) < 5:
            raise HandoverValidationError("summary must contain at least 5 non-whitespace characters.")

        if payload.incoming_analyst_id is not None:
            incoming_user = db.get(User, payload.incoming_analyst_id)
            if incoming_user is None or not incoming_user.is_active:
                raise HandoverValidationError(
                    f"Incoming analyst {payload.incoming_analyst_id} does not exist or is inactive."
                )

        alert_ids = _dedupe_uuids(payload.alert_ids)
        case_ids = _dedupe_uuids(payload.case_ids)
        note_ids = _dedupe_uuids(payload.important_note_ids)

        if alert_ids:
            existing_alert_ids = set(
                db.scalars(select(FraudAlert.id).where(FraudAlert.id.in_(alert_ids))).all()
            )
            missing_alerts = [str(aid) for aid in alert_ids if aid not in existing_alert_ids]
            if missing_alerts:
                raise HandoverValidationError(
                    f"Referenced alert IDs do not exist: {', '.join(missing_alerts)}"
                )

        if case_ids:
            cases = db.scalars(select(FraudCase).where(FraudCase.id.in_(case_ids))).all()
            cases_by_id = {case.id: case for case in cases}
            missing_cases = [str(cid) for cid in case_ids if cid not in cases_by_id]
            if missing_cases:
                raise HandoverValidationError(
                    f"Referenced case IDs do not exist: {', '.join(missing_cases)}"
                )
            if actor.role != UserRole.ADMIN:
                for cid in case_ids:
                    try:
                        ensure_case_access(cases_by_id[cid], actor)
                    except CasePermissionError as exc:
                        raise HandoverPermissionError(str(exc)) from exc

        if note_ids:
            notes = db.scalars(
                select(InvestigationNote).where(InvestigationNote.id.in_(note_ids))
            ).all()
            notes_by_id = {n.id: n for n in notes}
            missing_notes = [str(nid) for nid in note_ids if nid not in notes_by_id]
            if missing_notes:
                raise HandoverValidationError(
                    f"Referenced investigation note IDs do not exist: {', '.join(missing_notes)}"
                )
            if actor.role != UserRole.ADMIN:
                parent_case_ids = {n.case_id for n in notes}
                parent_cases = db.scalars(
                    select(FraudCase).where(FraudCase.id.in_(parent_case_ids))
                ).all()
                for parent_case in parent_cases:
                    try:
                        ensure_case_access(parent_case, actor)
                    except CasePermissionError as exc:
                        raise HandoverPermissionError(str(exc)) from exc

        handover = ShiftHandover(
            handover_reference=_generate_handover_reference(),
            outgoing_analyst_id=actor.id,
            incoming_analyst_id=payload.incoming_analyst_id,
            shift_start=shift_start,
            shift_end=shift_end,
            summary=summary,
            critical_incidents_summary=payload.critical_incidents_summary,
            outstanding_actions=payload.outstanding_actions,
            important_note_ids=[str(nid) for nid in note_ids],
        )
        db.add(handover)
        db.flush()

        for alert_id in alert_ids:
            db.add(HandoverAlert(handover_id=handover.id, alert_id=alert_id))
        for case_id in case_ids:
            db.add(HandoverCase(handover_id=handover.id, case_id=case_id))

        db.commit()

        created = db.scalar(
            select(ShiftHandover)
            .options(selectinload(ShiftHandover.alerts), selectinload(ShiftHandover.cases))
            .where(ShiftHandover.id == handover.id)
        )
        assert created is not None
        return _to_handover_out(created)

    @staticmethod
    def list_handovers(
        db: Session,
        *,
        actor: User,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[HandoverOut], int]:
        """List shift handovers newest first, scoped for non-admin analysts."""
        count_stmt = select(func.count(ShiftHandover.id))
        stmt = (
            select(ShiftHandover)
            .options(selectinload(ShiftHandover.alerts), selectinload(ShiftHandover.cases))
            .order_by(ShiftHandover.created_at.desc(), ShiftHandover.id.asc())
        )
        if actor.role != UserRole.ADMIN:
            scope = or_(
                ShiftHandover.outgoing_analyst_id == actor.id,
                ShiftHandover.incoming_analyst_id == actor.id,
            )
            count_stmt = count_stmt.where(scope)
            stmt = stmt.where(scope)

        total = db.scalar(count_stmt) or 0
        rows = db.scalars(stmt.limit(limit).offset(offset)).all()
        return [_to_handover_out(row) for row in rows], int(total)

    @staticmethod
    def get_handover(db: Session, handover_id: uuid.UUID, *, actor: User) -> HandoverOut:
        """Retrieve a single shift handover by ID with analyst-level access check."""
        handover = db.scalar(
            select(ShiftHandover)
            .options(selectinload(ShiftHandover.alerts), selectinload(ShiftHandover.cases))
            .where(ShiftHandover.id == handover_id)
        )
        if handover is None:
            raise HandoverNotFoundError(f"Shift handover {handover_id} was not found.")
        if (
            actor.role != UserRole.ADMIN
            and handover.outgoing_analyst_id != actor.id
            and handover.incoming_analyst_id != actor.id
        ):
            raise HandoverPermissionError(
                "Analysts may only view shift handovers they sent or received."
            )
        return _to_handover_out(handover)
