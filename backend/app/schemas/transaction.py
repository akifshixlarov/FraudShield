"""Transaction Pydantic schemas (Decimal amount for financial precision)."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class TransactionOut(BaseModel):
    """Transaction output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    transaction_reference: str
    customer_id: uuid.UUID
    account_id: uuid.UUID
    card_id: uuid.UUID | None
    beneficiary_id: uuid.UUID | None
    device_id: uuid.UUID | None
    amount: Decimal
    currency: str
    merchant_name: str
    merchant_category: str
    transaction_type: str
    transaction_channel: str
    transaction_status: str
    country_code: str
    city: str
    transaction_timestamp: datetime
    created_at: datetime
