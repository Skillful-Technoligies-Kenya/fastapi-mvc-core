from typing import Generic, TypeVar
from pydantic import BaseModel

SchemaType = TypeVar("SchemaType", bound=BaseModel)


class PaginatedResponse(BaseModel, Generic[SchemaType]):
    total: int
    skip: int
    limit: int
    has_more: bool
    items: list[SchemaType]


class CursorPaginatedResponse(BaseModel, Generic[SchemaType]):
    limit: int
    next_cursor: int | None
    has_more: bool
    items: list[SchemaType]
