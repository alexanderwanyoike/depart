"""Registry of Depart part-decomposition providers.

To add a provider: implement a Provider subclass in cloud.py and add its instance
to _PROVIDERS below.
"""

from .base import Provider
from .cloud import FalPartProvider

FAL_PART = FalPartProvider()

_PROVIDERS: tuple[Provider, ...] = (
    FAL_PART,
)


def list_providers() -> tuple[Provider, ...]:
    return _PROVIDERS


def resolve(provider_id: str | None = None) -> Provider:
    if not _PROVIDERS:
        raise LookupError("No part providers registered")
    if provider_id is None:
        return _PROVIDERS[0]
    for provider in _PROVIDERS:
        if provider.id == provider_id:
            return provider
    raise LookupError(f"No provider '{provider_id}'")
