"""Card Pydantic schemas (masked card_reference only)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CardOut(BaseModel):
    """Card output schema (never includes PAN, CVV, or PIN)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    card_reference: str
    card_type: str
    card_status: str
    issued_at: datetime
    expires_at: datetime
    created_at: datetime
