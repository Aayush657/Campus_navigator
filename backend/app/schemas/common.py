from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class RequestModel(BaseModel):
    """Base for request bodies. extra="forbid" rejects unknown fields, which is our protection
    against mass assignment: a client cannot sneak in {"role": "admin"} or {"status": "approved"}."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


LatLngOut = tuple[float, float]
