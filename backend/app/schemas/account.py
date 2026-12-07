"""Account Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AccountOut(BaseModel):
    """Account output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    account_reference: str
    account_type: str
    currency: str
    account_status: str
    created_at: datetime
    updated_at: datetime
