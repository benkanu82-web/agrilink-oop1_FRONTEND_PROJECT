"""Custom exceptions used across AgriLink."""


class ValidationError(ValueError):
    """Raised when a value fails validation (bad phone, negative price, ...)."""


class AuthError(ValueError):
    """Raised when a login or account action is refused."""


class InsufficientStockError(Exception):
    """Raised when a buyer orders more produce than a listing has left."""


class RepositoryError(Exception):
    """Raised when the storage layer (PostgreSQL or memory) cannot do something."""
