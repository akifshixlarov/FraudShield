"""Customer Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr


class CustomerOut(BaseModel):
    """Customer output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_reference: str
    first_name: str
    last_name: str
    email: EmailStr
    phone_number: str
    customer_status: str
    created_at: datetime
    updated_at: datetime
