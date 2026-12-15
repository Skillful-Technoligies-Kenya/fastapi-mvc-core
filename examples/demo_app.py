from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, relationship
from fastapi_mvc_core import (
    BaseController,
    BaseService,
    RequestContext,
    SoftDeleteMixin,
    TenantMixin,
    TimestampMixin,
    build_schemas_from_model,
    scaffold_crud_router,
)

engine = create_async_engine("sqlite+aiosqlite:///./demo.db", echo=False)
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


class Category(Base, TimestampMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    items = relationship("Item", back_populates="category", lazy="raise_on_sql")


class Item(Base, TimestampMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), index=True, nullable=False)
    description = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    created_by = Column(Integer, nullable=True, info={"read_only": True})

    category = relationship("Category", back_populates="items", lazy="raise_on_sql")


class ItemService(BaseService[Item, Any, Any]):
    def __init__(self):
        super().__init__(Item)

    async def before_add(
        self, db: AsyncSession, data: dict[str, Any], ctx: RequestContext | None
    ) -> dict[str, Any]:
        data = await super().before_add(db, data, ctx)
        data["title"] = data["title"].strip().title()
        if ctx and ctx.user_id is not None:
            data["created_by"] = ctx.user_id
        return data

    async def before_delete(
        self, db: AsyncSession, obj: Item, ctx: RequestContext | None
    ) -> None:
        if obj.is_active:
            raise ValueError("Cannot delete an active item. Deactivate it first.")


class ItemController(BaseController[Item, Any, Any, Any, ItemService]):
    def __init__(self):
        super().__init__(service=ItemService(), resource_name="Item")

    async def delete(
        self,
        db: AsyncSession,
        obj_id: Any,
        *,
        hard_delete: bool = False,
        ctx: RequestContext | None = None,
    ) -> dict[str, str]:
        try:
            return await super().delete(db, obj_id, hard_delete=hard_delete, ctx=ctx)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(title="Demo App Using fastapi-mvc-core", lifespan=lifespan)

# Zero-boilerplate resource
app.include_router(scaffold_crud_router(Category, db_dependency=get_async_db))

# Custom hooks + optional nested category response
_base_item_bundle = build_schemas_from_model(Item)


class CategoryBrief(BaseModel):
    id: int
    name: str
    slug: str
    model_config = ConfigDict(from_attributes=True)


class ItemDetailResponse(_base_item_bundle.response):  # type: ignore
    category: CategoryBrief | None = None


item_bundle = type(_base_item_bundle)(
    create=_base_item_bundle.create,
    update=_base_item_bundle.update,
    filter=_base_item_bundle.filter,
    response=ItemDetailResponse,
)

app.include_router(
    scaffold_crud_router(
        Item,
        db_dependency=get_async_db,
        controller=ItemController(),
        schemas=item_bundle,
    )
)
