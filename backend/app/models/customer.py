"""Customer ORM model."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.account import Account
    from app.models.beneficiary import Beneficiary
    from app.models.device import Device
    from app.models.login_event import LoginEvent
    from app.models.security_event import CustomerSecurityEvent
    from app.models.transaction import Transaction


class Customer(TimestampMixin, Base):
    """Synthetic bank customer record."""

    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_reference: Mapped[str] = mapped_column(
        String(32), unique=True, nullable=False, index=True
    )
    first_name: Mapped[str] = mapped_column(String(80), nullable=False)
    last_name: Mapped[str] = mapped_column(String(80), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")

    accounts: Mapped[list["Account"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )
    devices: Mapped[list["Device"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )
    beneficiaries: Mapped[list["Beneficiary"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="customer")
    login_events: Mapped[list["LoginEvent"]] = relationship(back_populates="customer")
    security_events: Mapped[list["CustomerSecurityEvent"]] = relationship(
        back_populates="customer", cascade="all, delete-orphan"
    )
