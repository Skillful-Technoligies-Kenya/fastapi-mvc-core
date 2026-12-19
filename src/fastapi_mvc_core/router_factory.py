from collections.abc import AsyncGenerator, Callable
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi_mvc_core.base_controller import BaseController
from fastapi_mvc_core.base_schema import CursorPaginatedResponse, PaginatedResponse
from fastapi_mvc_core.context import RequestContext, default_context

DbDependency = Callable[..., AsyncGenerator[AsyncSession, None] | Any]


def _parse_include(include: str | None) -> list[str] | None:
    if not include:
        return None
    return [rel.strip() for rel in include.split(",") if rel.strip()]


def create_crud_router(
    *,
    prefix: str,
    tags: list[str],
    controller: BaseController,
    db_dependency: DbDependency,
    create_schema: type[BaseModel],
    update_schema: type[BaseModel],
    response_schema: type[BaseModel],
    filter_schema: type[BaseModel] | None = None,
    context_dependency: Callable[..., RequestContext] = default_context,
    enable_cursor_endpoint: bool = True,
) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=tags)

    def get_filters(
        params: Any = Depends(filter_schema) if filter_schema else None,
    ) -> dict[str, Any]:
        return params.model_dump(exclude_none=True) if params else {}

    async def reload_with_includes(
        obj: Any,
        include: str | None,
        db: AsyncSession,
        ctx: RequestContext,
    ) -> Any:
        relations = _parse_include(include)
        if not relations:
            return obj

        loaded_obj = await controller.service.get_by_id(
            db, obj.id, include=relations, ctx=ctx
        )
        if loaded_obj is None:
            raise HTTPException(
                status_code=500, detail="Resource could not be reloaded"
            )
        return loaded_obj

    @router.post("/", response_model=response_schema, status_code=201)
    async def create_item(
        payload: create_schema,  # type: ignore
        include: str | None = Query(
            default=None, description="Comma-separated relations to eager-load"
        ),
        db: AsyncSession = Depends(db_dependency),
        ctx: RequestContext = Depends(context_dependency),
    ):
        obj = await controller.create(db, payload, ctx=ctx)
        return await reload_with_includes(obj, include, db, ctx)

    @router.get("/", response_model=PaginatedResponse[response_schema])  # type: ignore
    async def list_items(
        skip: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=200),
        sort_by: str = Query(default="id"),
        descending: bool = Query(default=False),
        include: str | None = Query(
            default=None, description="Comma-separated relations to eager-load"
        ),
        filters: dict[str, Any] = Depends(get_filters),
        db: AsyncSession = Depends(db_dependency),
        ctx: RequestContext = Depends(context_dependency),
    ):
        return await controller.get_all(
            db,
            skip=skip,
            limit=limit,
            sort_by=sort_by,
            descending=descending,
            include=_parse_include(include),
            filters=filters,
            ctx=ctx,
        )

    if enable_cursor_endpoint:

        @router.get("/cursor", response_model=CursorPaginatedResponse[response_schema])  # type: ignore
        async def list_items_cursor(
            cursor: int | None = Query(default=None),
            limit: int = Query(default=20, ge=1, le=200),
            include: str | None = Query(
                default=None, description="Comma-separated relations to eager-load"
            ),
            filters: dict[str, Any] = Depends(get_filters),
            db: AsyncSession = Depends(db_dependency),
            ctx: RequestContext = Depends(context_dependency),
        ):
            return await controller.get_cursor_page(
                db,
                cursor=cursor,
                limit=limit,
                include=_parse_include(include),
                filters=filters,
                ctx=ctx,
            )

    @router.get("/{obj_id}", response_model=response_schema)
    async def get_item(
        obj_id: int,
        include: str | None = Query(
            default=None, description="Comma-separated relations to eager-load"
        ),
        db: AsyncSession = Depends(db_dependency),
        ctx: RequestContext = Depends(context_dependency),
    ):
        return await controller.get_by_id(
            db, obj_id, include=_parse_include(include), ctx=ctx
        )

    @router.patch("/{obj_id}", response_model=response_schema)
    async def update_item(
        obj_id: int,
        payload: update_schema,  # type: ignore
        include: str | None = Query(
            default=None, description="Comma-separated relations to eager-load"
        ),
        db: AsyncSession = Depends(db_dependency),
        ctx: RequestContext = Depends(context_dependency),
    ):
        obj = await controller.update(db, obj_id, payload, ctx=ctx)
        return await reload_with_includes(obj, include, db, ctx)

    @router.delete("/{obj_id}")
    async def delete_item(
        obj_id: int,
        hard_delete: bool = Query(default=False),
        db: AsyncSession = Depends(db_dependency),
        ctx: RequestContext = Depends(context_dependency),
    ):
        return await controller.delete(db, obj_id, hard_delete=hard_delete, ctx=ctx)

    return router
