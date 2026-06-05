"""Domain-specific exceptions for BitePlate.

Using a small hierarchy of custom exceptions (rather than raising bare
``ValueError`` everywhere) lets the UI layer catch problems precisely and
show a friendly message - one of the secure-coding requirements of the
assignment brief.
"""


class BitePlateError(Exception):
    """Base class for every error raised by the BitePlate domain."""


class ValidationError(BitePlateError):
    """Raised when user-supplied data fails a validation rule."""


class InvalidTableTransition(BitePlateError):
    """Raised when a table is moved to a status it cannot legally reach."""


class OrderStateError(BitePlateError):
    """Raised when an operation is not allowed for the order's current state."""


class PermissionDenied(BitePlateError):
    """Raised when a staff member lacks the permission for an action."""


class KitchenQueueError(BitePlateError):
    """Raised for illegal kitchen-queue operations (e.g. undo with no history)."""
