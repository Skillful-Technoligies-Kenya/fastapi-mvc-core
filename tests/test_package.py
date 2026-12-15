from collections.abc import AsyncGenerator
from typing import Any
import pytest
import pytest_asyncio
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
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

TENANT_A = {"X-Tenant-Id": "10", "X-User-Id": "42"}
TENANT_B = {"X-Tenant-Id": "20", "X-User-Id": "99"}


class TestBase(DeclarativeBase):
    pass


class Category(TestBase, TimestampMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    slug = Column(String(100), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    items = relationship("Item", back_populates="category", lazy="raise_on_sql")


class Item(TestBase, TimestampMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), index=True, nullable=False)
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


@pytest_asyncio.fixture
async def client(tmp_path) -> AsyncGenerator[AsyncClient, None]:
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'pkg_test.db'}"
    engine = create_async_engine(db_url, echo=False)
    SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(TestBase.metadata.create_all)

    async def get_db() -> AsyncGenerator[AsyncSession, None]:
        async with SessionLocal() as session:
            yield session

    app = FastAPI()
    app.include_router(scaffold_crud_router(Category, db_dependency=get_db))

    base_bundle = build_schemas_from_model(Item)

    class CategoryBrief(BaseModel):
        id: int
        name: str
        slug: str
        model_config = ConfigDict(from_attributes=True)

    class ItemDetailResponse(base_bundle.response):  # type: ignore
        category: CategoryBrief | None = None

    bundle = type(base_bundle)(
        create=base_bundle.create,
        update=base_bundle.update,
        filter=base_bundle.filter,
        response=ItemDetailResponse,
    )
    app.include_router(
        scaffold_crud_router(
            Item,
            db_dependency=get_db,
            controller=ItemController(),
            schemas=bundle,
        )
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    await engine.dispose()


@pytest.mark.asyncio
async def test_package_end_to_end(client: AsyncClient):
    cat_res = await client.post(
        "/categories/",
        json={"name": "Hardware", "slug": "hardware"},
        headers=TENANT_A,
    )
    assert cat_res.status_code == 201
    cat_id = cat_res.json()["id"]

    # Tenant isolation
    assert (await client.get(f"/categories/{cat_id}", headers=TENANT_B)).status_code == 404

    # Custom before_add hook & eager loading
    item_res = await client.post(
        "/items/",
        json={"title": "  wireless mouse  ", "category_id": cat_id},
        headers=TENANT_A,
    )
    assert item_res.status_code == 201
    item = item_res.json()
    assert item["title"] == "Wireless Mouse"
    assert item["created_by"] == 42

    detail = await client.get(f"/items/{item['id']}?include=category", headers=TENANT_A)
    assert detail.status_code == 200
    assert detail.json()["category"]["slug"] == "hardware"

    # Custom before_delete hook + soft delete
    blocked = await client.delete(f"/items/{item['id']}", headers=TENANT_A)
    assert blocked.status_code == 400

    await client.patch(f"/items/{item['id']}", json={"is_active": False}, headers=TENANT_A)
    deleted = await client.delete(f"/items/{item['id']}", headers=TENANT_A)
    assert deleted.status_code == 200
    assert (await client.get(f"/items/{item['id']}", headers=TENANT_A)).status_code == 404

    # Cursor & offset pagination
    for i in range(4):
        await client.post(
            "/items/",
            json={"title": f"Monitor {i}", "category_id": cat_id},
            headers=TENANT_A,
        )

    page = await client.get("/items/?skip=0&limit=2&search=Monitor", headers=TENANT_A)
    assert page.json()["total"] == 4
    assert page.json()["has_more"] is True

    cursor_page = await client.get("/items/cursor?limit=2", headers=TENANT_A)
    assert cursor_page.json()["has_more"] is True
    assert cursor_page.json()["next_cursor"] is not None
