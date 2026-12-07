"""Phase 6 Shift Handover package."""


class HandoverNotFoundError(Exception):
    """Raised when a ShiftHandover record cannot be found."""


class HandoverValidationError(ValueError):
    """Raised when shift handover inputs or referenced entities fail validation."""


class HandoverPermissionError(PermissionError):
    """Raised when an analyst attempts to link a case they are not authorized to access."""


from app.handovers.service import HandoverService  # noqa: E402

__all__ = [
    "HandoverNotFoundError",
    "HandoverPermissionError",
    "HandoverService",
    "HandoverValidationError",
]
