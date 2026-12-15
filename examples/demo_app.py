from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from fastapi_mvc_core import (
    BaseController,
    BaseService,
    RequestContext,
    SoftDeleteMixin,
    TenantMixin,
    TimestampMixin,
    UserAuditMixin,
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


class Category(Base, TimestampMixin, UserAuditMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    items: Mapped[list["Item"]] = relationship(
        "Item", back_populates="category", lazy="raise_on_sql"
    )


class Item(Base, TimestampMixin, UserAuditMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)

    category: Mapped["Category"] = relationship(
        "Category", back_populates="items", lazy="raise_on_sql"
    )


class ItemService(BaseService[Item, Any, Any]):
    def __init__(self):
        super().__init__(Item)

    async def before_add(
        self, db: AsyncSession, data: dict[str, Any], ctx: RequestContext | None
    ) -> dict[str, Any]:
        data = await super().before_add(db, data, ctx)
        data["title"] = data["title"].strip().title()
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
