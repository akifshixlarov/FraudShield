"""Login Event Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LoginEventOut(BaseModel):
    """Login event output schema (never includes passwords or session tokens)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    device_id: uuid.UUID | None
    ip_address: str
    country_code: str
    city: str
    authentication_method: str
    authentication_status: str
    event_timestamp: datetime
    created_at: datetime
