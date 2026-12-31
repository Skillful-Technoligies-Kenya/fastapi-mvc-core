from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any, Generic, TypeVar
from pydantic import BaseModel
from sqlalchemy import (
    Select,
    String,
    asc,
    cast,
    desc,
    func,
    inspect as sa_inspect,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import RelationshipDirection, joinedload, selectinload
from sqlalchemy.orm.interfaces import LoaderOption
from fastapi_mvc_core.context import RequestContext
from fastapi_mvc_core.mixins import SoftDeleteMixin, TenantMixin, UserAuditMixin

ModelType = TypeVar("ModelType", bound=Any)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class BaseService(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    default_includes: tuple[str, ...] = ()

    def __init__(self, model: type[ModelType]):
        self.model = model
        self._valid_relationships = set(sa_inspect(model).relationships.keys())

    # --- Internal Query Scoping & Eager Loading ---
    def _base_query(
        self, ctx: RequestContext | None = None, include_deleted: bool = False
    ) -> Select:
        stmt = select(self.model)

        if issubclass(self.model, SoftDeleteMixin) and not include_deleted:
            stmt = stmt.where(self.model.deleted_at.is_(None))

        if issubclass(self.model, TenantMixin) and ctx and ctx.tenant_id is not None:
            stmt = stmt.where(self.model.tenant_id == ctx.tenant_id)

        return stmt

    def _build_load_options(
        self, include: Sequence[str] | None = None
    ) -> list[LoaderOption]:
        requested = set(self.default_includes) | set(include or ())
        mapper = sa_inspect(self.model)
        options: list[LoaderOption] = []

        for rel_name in requested:
            if rel_name not in self._valid_relationships:
                continue
            rel_prop = mapper.relationships[rel_name]
            attr = getattr(self.model, rel_name)
            if rel_prop.direction == RelationshipDirection.MANYTOONE:
                options.append(joinedload(attr))
            else:
                options.append(selectinload(attr))
        return options

    def apply_filters(self, stmt: Select, filters: dict[str, Any]) -> Select:
        remaining = dict(filters)
        search = remaining.pop("search", None)
        if search:
            columns = list(self.model.__table__.columns)
            if columns:
                stmt = stmt.where(
                    or_(
                        *(
                            cast(col, String).ilike(f"%{search}%")
                            for col in columns
                        )
                    )
                )

        for field, value in remaining.items():
            if value is not None and hasattr(self.model, field):
                stmt = stmt.where(getattr(self.model, field) == value)
        return stmt

    # --- Async Lifecycle Hooks ---
    async def before_add(
        self, db: AsyncSession, data: dict[str, Any], ctx: RequestContext | None
    ) -> dict[str, Any]:
        if issubclass(self.model, TenantMixin) and ctx and ctx.tenant_id is not None:
            data.setdefault("tenant_id", ctx.tenant_id)
        if issubclass(self.model, UserAuditMixin) and ctx and ctx.user_id is not None:
            data.setdefault("created_by", ctx.user_id)
        return data

    async def after_add(
        self, db: AsyncSession, obj: ModelType, ctx: RequestContext | None
    ) -> ModelType:
        return obj

    async def before_update(
        self,
        db: AsyncSession,
        obj: ModelType,
        data: dict[str, Any],
        ctx: RequestContext | None,
    ) -> dict[str, Any]:
        if issubclass(self.model, UserAuditMixin) and ctx and ctx.user_id is not None:
            data.setdefault("updated_by", ctx.user_id)
        return data

    async def after_update(
        self, db: AsyncSession, obj: ModelType, ctx: RequestContext | None
    ) -> ModelType:
        return obj

    async def before_delete(
        self, db: AsyncSession, obj: ModelType, ctx: RequestContext | None
    ) -> None:
        pass

    async def after_delete(
        self, db: AsyncSession, obj: ModelType, ctx: RequestContext | None
    ) -> None:
        pass

    # --- Async Core CRUD Operations ---
    async def create(
        self,
        db: AsyncSession,
        payload: CreateSchemaType,
        ctx: RequestContext | None = None,
    ) -> ModelType:
        raw_data = payload.model_dump()
        processed_data = await self.before_add(db, raw_data, ctx)

        obj = self.model(**processed_data)
        db.add(obj)
        await db.commit()
        await db.refresh(obj)

        return await self.after_add(db, obj, ctx)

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
    ) -> tuple[list[ModelType], int]:
        stmt = self._base_query(ctx=ctx)
        if filters:
            stmt = self.apply_filters(stmt, filters)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar_one()

        sort_col = getattr(self.model, sort_by, self.model.id)
        stmt = stmt.order_by(desc(sort_col) if descending else asc(sort_col))

        load_opts = self._build_load_options(include)
        if load_opts:
            stmt = stmt.options(*load_opts)

        result = await db.execute(stmt.offset(skip).limit(limit))
        return list(result.scalars().unique().all()), total

    async def get_cursor_page(
        self,
        db: AsyncSession,
        *,
        cursor: int | None = None,
        limit: int = 50,
        include: Sequence[str] | None = None,
        filters: dict[str, Any] | None = None,
        ctx: RequestContext | None = None,
    ) -> tuple[list[ModelType], int | None, bool]:
        stmt = self._base_query(ctx=ctx)
        if filters:
            stmt = self.apply_filters(stmt, filters)

        if cursor is not None:
            stmt = stmt.where(self.model.id > cursor)

        load_opts = self._build_load_options(include)
        if load_opts:
            stmt = stmt.options(*load_opts)

        stmt = stmt.order_by(asc(self.model.id)).limit(limit + 1)
        rows = list((await db.execute(stmt)).scalars().unique().all())

        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = items[-1].id if has_more and items else None
        return items, next_cursor, has_more

    async def get_by_id(
        self,
        db: AsyncSession,
        obj_id: Any,
        *,
        include: Sequence[str] | None = None,
        ctx: RequestContext | None = None,
    ) -> ModelType | None:
        stmt = self._base_query(ctx=ctx).where(self.model.id == obj_id)
        load_opts = self._build_load_options(include)
        if load_opts:
            stmt = stmt.options(*load_opts)

        result = await db.execute(stmt)
        return result.scalars().unique().one_or_none()

    async def update(
        self,
        db: AsyncSession,
        obj: ModelType,
        payload: UpdateSchemaType,
        ctx: RequestContext | None = None,
    ) -> ModelType:
        raw_data = payload.model_dump(exclude_unset=True)
        processed_data = await self.before_update(db, obj, raw_data, ctx)

        for key, value in processed_data.items():
            setattr(obj, key, value)

        await db.commit()
        await db.refresh(obj)
        return await self.after_update(db, obj, ctx)

    async def delete(
        self,
        db: AsyncSession,
        obj: ModelType,
        *,
        hard_delete: bool = False,
        ctx: RequestContext | None = None,
    ) -> None:
        await self.before_delete(db, obj, ctx)

        if isinstance(obj, SoftDeleteMixin) and not hard_delete:
            obj.deleted_at = datetime.now(timezone.utc)
            if isinstance(obj, UserAuditMixin) and ctx and ctx.user_id is not None:
                obj.updated_by = ctx.user_id
        else:
            await db.delete(obj)

        await db.commit()
        await self.after_delete(db, obj, ctx)
