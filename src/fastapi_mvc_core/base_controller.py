from collections.abc import Sequence
from typing import Any, Generic, TypeVar
from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi_mvc_core.base_schema import CursorPaginatedResponse, PaginatedResponse
from fastapi_mvc_core.base_service import (
    BaseService,
    CreateSchemaType,
    ModelType,
    UpdateSchemaType,
)
from fastapi_mvc_core.context import RequestContext

ServiceType = TypeVar("ServiceType", bound=BaseService)
ResponseSchemaType = TypeVar("ResponseSchemaType", bound=BaseModel)


class BaseController(
    Generic[ModelType, CreateSchemaType, UpdateSchemaType, ResponseSchemaType, ServiceType]
):
    def __init__(self, service: ServiceType, resource_name: str = "Resource"):
        self.service = service
        self.resource_name = resource_name

    # --- Authorization & Request Hooks ---
    async def check_access(
        self,
        db: AsyncSession,
        obj: ModelType,
        action: str,
        ctx: RequestContext | None,
    ) -> None:
        pass

    async def before_create_request(
        self,
        db: AsyncSession,
        payload: CreateSchemaType,
        ctx: RequestContext | None,
    ) -> CreateSchemaType:
        return payload

    # --- Async CRUD Handlers ---
    async def create(
        self,
        db: AsyncSession,
        payload: CreateSchemaType,
        ctx: RequestContext | None = None,
    ) -> ModelType:
        validated = await self.before_create_request(db, payload, ctx)
        return await self.service.create(db, validated, ctx=ctx)

    async def get_all(
        self,
        db: AsyncSession,
        *,
        skip: int = 0,
        limit: int = 100,
        sort_by: str = "id",
        descending: bool = False,
        include: Sequence[str] | None = None,
        filters: dict[str, Any] | None = None,
        ctx: RequestContext | None = None,
    ) -> PaginatedResponse[ResponseSchemaType]:
        items, total = await self.service.get_all(
            db,
            skip=skip,
            limit=limit,
            sort_by=sort_by,
            descending=descending,
            include=include,
            filters=filters,
            ctx=ctx,
        )
        # FastAPI applies the concrete response schema at the route boundary.
        return PaginatedResponse.model_construct(
            total=total,
            skip=skip,
            limit=limit,
            has_more=(skip + len(items)) < total,
            items=items,
        )

    async def get_cursor_page(
        self,
        db: AsyncSession,
        *,
        cursor: int | None = None,
        limit: int = 50,
        include: Sequence[str] | None = None,
        filters: dict[str, Any] | None = None,
        ctx: RequestContext | None = None,
    ) -> CursorPaginatedResponse[ResponseSchemaType]:
        items, next_cursor, has_more = await self.service.get_cursor_page(
            db,
            cursor=cursor,
            limit=limit,
            include=include,
            filters=filters,
            ctx=ctx,
        )
        # FastAPI applies the concrete response schema at the route boundary.
        return CursorPaginatedResponse.model_construct(
            limit=limit,
            next_cursor=next_cursor,
            has_more=has_more,
            items=items,
        )

    async def get_by_id(
        self,
        db: AsyncSession,
        obj_id: Any,
        *,
        include: Sequence[str] | None = None,
        ctx: RequestContext | None = None,
    ) -> ModelType:
        obj = await self.service.get_by_id(db, obj_id, include=include, ctx=ctx)
        if not obj:
            raise HTTPException(status_code=404, detail=f"{self.resource_name} not found")
        await self.check_access(db, obj, "read", ctx)
        return obj

    async def update(
        self,
        db: AsyncSession,
        obj_id: Any,
        payload: UpdateSchemaType,
        ctx: RequestContext | None = None,
    ) -> ModelType:
        obj = await self.get_by_id(db, obj_id, ctx=ctx)
        await self.check_access(db, obj, "update", ctx)
        return await self.service.update(db, obj, payload, ctx=ctx)

    async def delete(
        self,
        db: AsyncSession,
        obj_id: Any,
        *,
        hard_delete: bool = False,
        ctx: RequestContext | None = None,
    ) -> dict[str, str]:
        obj = await self.get_by_id(db, obj_id, ctx=ctx)
        await self.check_access(db, obj, "delete", ctx)
        await self.service.delete(db, obj, hard_delete=hard_delete, ctx=ctx)
        return {"detail": f"{self.resource_name} deleted"}
