"""Exceptions raised by the ARTEX client."""

from __future__ import annotations

from typing import Any


class ArtexError(Exception):
    """Base class of every error this package raises."""


class ArtexConnectionError(ArtexError):
    """The server could not be reached, or the connection broke mid-request."""


class UnsupportedOperationError(ArtexError):
    """The ARTEX API has no endpoint for this operation on this resource."""


class APIError(ArtexError):
    """The server answered with a non-2xx status.

    ``message`` is the server's ``{"error": ...}`` text when it sent one,
    ``status`` the HTTP status code and ``body`` the decoded response body.
    """

    def __init__(self, status: int, message: str, *, method: str = "", path: str = "", body: Any = None):
        super().__init__(f"{status} {message}" if message else str(status))
        self.status = status
        self.message = message
        self.method = method
        self.path = path
        self.body = body


class BadRequestError(APIError):
    """400: the server rejected the request body or parameters."""


class AuthenticationError(APIError):
    """401: no session token, an expired one, or wrong login credentials."""


class ForbiddenError(APIError):
    """403: the session is valid but the action is not allowed."""


class NotFoundError(APIError):
    """404: the resource does not exist."""


class ConflictError(APIError):
    """409: the request conflicts with the resource's current state."""


class RateLimitError(APIError):
    """429: too many requests. ``retry_after`` is in seconds when the server said."""

    def __init__(self, *args: Any, retry_after: float | None = None, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.retry_after = retry_after


class ServerError(APIError):
    """5xx: the server failed, or a dependency such as its database is down."""


_STATUS_ERRORS: dict[int, type[APIError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    403: ForbiddenError,
    404: NotFoundError,
    409: ConflictError,
    429: RateLimitError,
}


def error_for_status(status: int) -> type[APIError]:
    """Return the exception class that stands for an HTTP status."""
    if status in _STATUS_ERRORS:
        return _STATUS_ERRORS[status]
    return ServerError if status >= 500 else APIError
