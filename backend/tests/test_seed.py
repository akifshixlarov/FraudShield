"""Seed data idempotency, count verification, safety guard, and data hygiene tests."""

from __future__ import annotations

import re

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.init_db import seed_database
from app.models import Card, User

EXPECTED_COUNTS = {
    "users": 3,
    "analysts": 2,
    "customers": 20,
    "accounts": 28,
    "cards": 24,
    "devices": 34,
    "beneficiaries": 27,
    "transactions": 160,
    "login_events": 126,
    "customer_security_events": 6,
    "fraud_rules": 14,
}


def test_seed_database_exact_counts_and_idempotency(db_session: Session) -> None:
    """seed_database() produces exact expected counts and is idempotent on repeat runs."""
    first_counts = seed_database(db_session, reset=True)
    assert first_counts == EXPECTED_COUNTS

    second_counts = seed_database(db_session, reset=False)
    assert second_counts == EXPECTED_COUNTS


def test_seed_database_reset_forbidden_in_production(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """seed_database(reset=True) raises RuntimeError when environment is 'production'."""
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")

    with pytest.raises(RuntimeError, match="production"):
        seed_database(db_session, reset=True)


def test_seed_data_no_plaintext_passwords_and_masked_cards_only(db_session: Session) -> None:
    """Seeded users store Argon2id hashes only and seeded cards store masked references only."""
    settings = get_settings()
    seed_database(db_session, reset=True)

    users = list(db_session.scalars(select(User)).all())
    assert len(users) == EXPECTED_COUNTS["users"]
    plaintext_passwords = {
        settings.seed_admin_password,
        settings.seed_analyst1_password,
        settings.seed_analyst2_password,
    }
    for user in users:
        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash not in plaintext_passwords

    cards = list(db_session.scalars(select(Card)).all())
    assert len(cards) == EXPECTED_COUNTS["cards"]
    for card in cards:
        assert "****" in card.card_reference
        assert not re.search(r"\d{12,19}", card.card_reference)
