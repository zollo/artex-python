"""Python client for the ARTEX penetration testing platform.

from artex_client import ArtexClient

client = ArtexClient("http://127.0.0.1:8787")
client.login("ARTEX", "password")
task = client.tasks.create(description="Test the staging shop", goal="Find auth bypasses")
client.tasks.pause(task["id"])
"""

from ._version import __version__
from .client import ArtexClient, Response
from .errors import (
    APIError,
    ArtexConnectionError,
    ArtexError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ServerError,
    UnsupportedOperationError,
)
from .resources import ARTEX070, FLAVORS, OFFICIAL, SPECS, Action, Collection, ResourceSpec

__all__ = [
    "ARTEX070",
    "FLAVORS",
    "OFFICIAL",
    "SPECS",
    "APIError",
    "Action",
    "ArtexClient",
    "ArtexConnectionError",
    "ArtexError",
    "AuthenticationError",
    "BadRequestError",
    "Collection",
    "ConflictError",
    "ForbiddenError",
    "NotFoundError",
    "RateLimitError",
    "ResourceSpec",
    "Response",
    "ServerError",
    "UnsupportedOperationError",
    "__version__",
]
