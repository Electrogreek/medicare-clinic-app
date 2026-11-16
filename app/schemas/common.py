"""Common/shared Pydantic schemas."""
from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Standard paginated list response."""
    items: list[T]
    page: int
    page_size: int
    total: int
    pages: int
