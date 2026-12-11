"""RawRequest -> Request: requester and area from the registry only, anchor date, clean text."""
from __future__ import annotations

from receipt_agent.models import RawRequest, Registry, Request


def clean_request(raw: RawRequest, registry: Registry) -> Request:
    """A declared area that differs from the registry becomes a flag; it never changes the area."""
    raise NotImplementedError
