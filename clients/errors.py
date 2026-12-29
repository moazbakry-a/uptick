"""Errors of the outside services. Every message is written for the user and never holds a key."""

from datetime import datetime


class ServiceError(Exception):
    """A service did not give a useful answer."""


class KeyProblem(ServiceError):
    """The key is missing, wrong or has no access."""


class LimitReached(ServiceError):
    """A free limit is used up. Saved work stays saved, so the user can continue later."""

    def __init__(self, message: str, resets_at: datetime | None = None):
        super().__init__(message)
        self.resets_at = resets_at


class BadAnswer(ServiceError):
    """The AI answered twice in a form that the code can't read."""
