"""Device Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DeviceOut(BaseModel):
    """Device output schema."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    customer_id: uuid.UUID
    device_reference: str
    device_type: str
    operating_system: str
    browser: str
    first_seen_at: datetime
    last_seen_at: datetime
    is_trusted: bool
    created_at: datetime
    updated_at: datetime
