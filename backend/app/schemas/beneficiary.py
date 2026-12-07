"""Beneficiary Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BeneficiaryOut(BaseModel):
    """Beneficiary output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    beneficiary_reference: str
    beneficiary_name: str
    bank_name: str
    country_code: str
    is_active: bool
    created_at: datetime
