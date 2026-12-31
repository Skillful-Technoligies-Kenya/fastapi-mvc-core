from collections.abc import AsyncGenerator
from enum import Enum as PythonEnum
from typing import Any
import pytest
import pytest_asyncio
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Boolean, Enum, ForeignKey, Integer, String, select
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

TENANT_A_USER_1 = {"X-Tenant-Id": "10", "X-User-Id": "42"}
TENANT_A_USER_2 = {"X-Tenant-Id": "10", "X-User-Id": "77"}
TENANT_B_USER_3 = {"X-Tenant-Id": "20", "X-User-Id": "99"}


class TestBase(DeclarativeBase):
    pass


class Category(TestBase, TimestampMixin, UserAuditMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    items: Mapped[list["Item"]] = relationship(
        "Item", back_populates="category", lazy="raise_on_sql"
    )


class Item(TestBase, TimestampMixin, UserAuditMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)

    category: Mapped["Category"] = relationship(
        "Category", back_populates="items", lazy="raise_on_sql"
    )


class SearchStatus(PythonEnum):
    PUBLISHED = "published"
    DRAFT = "draft"


class SearchRecord(TestBase):
    __tablename__ = "search_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[SearchStatus] = mapped_column(Enum(SearchStatus), nullable=False)
    reference: Mapped[int] = mapped_column(Integer, nullable=False)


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
async def test_package_end_to_end_with_mapped_mixins_and_audit_fields(client: AsyncClient):
    cat_res = await client.post(
        "/categories/",
        json={"name": "Hardware", "slug": "hardware"},
        headers=TENANT_A_USER_1,
    )
    assert cat_res.status_code == 201
    cat_data = cat_res.json()
    cat_id = cat_data["id"]
    assert cat_data["created_by"] == 42
    assert cat_data["updated_by"] is None

    # Tenant isolation
    assert (await client.get(f"/categories/{cat_id}", headers=TENANT_B_USER_3)).status_code == 404

    # Custom before_add hook, UserAuditMixin created_by, and eager loading
    item_res = await client.post(
        "/items/?include=category",
        json={"title": "  wireless mouse  ", "category_id": cat_id},
        headers=TENANT_A_USER_1,
    )
    assert item_res.status_code == 201
    item = item_res.json()
    assert item["title"] == "Wireless Mouse"
    assert item["created_by"] == 42
    assert item["updated_by"] is None
    assert item["category"]["slug"] == "hardware"

    detail = await client.get(f"/items/{item['id']}?include=category", headers=TENANT_A_USER_1)
    assert detail.status_code == 200
    assert detail.json()["category"]["slug"] == "hardware"

    # Custom before_delete hook + UserAuditMixin updated_by on update & soft delete
    blocked = await client.delete(f"/items/{item['id']}", headers=TENANT_A_USER_1)
    assert blocked.status_code == 400

    patch_res = await client.patch(
        f"/items/{item['id']}?include=category",
        json={"is_active": False},
        headers=TENANT_A_USER_2,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["created_by"] == 42
    assert patch_res.json()["updated_by"] == 77

    deleted = await client.delete(f"/items/{item['id']}", headers=TENANT_A_USER_2)
    assert deleted.status_code == 200
    assert (await client.get(f"/items/{item['id']}", headers=TENANT_A_USER_1)).status_code == 404

    # Cursor & offset pagination
    for i in range(4):
        await client.post(
            "/items/?include=category",
            json={"title": f"Monitor {i}", "category_id": cat_id},
            headers=TENANT_A_USER_1,
        )

    page = await client.get(
        "/items/?skip=0&limit=2&search=Monitor&include=category",
        headers=TENANT_A_USER_1,
    )
    assert page.json()["total"] == 4
    assert page.json()["has_more"] is True

    cursor_page = await client.get(
        "/items/cursor?limit=2&include=category", headers=TENANT_A_USER_1
    )
    assert cursor_page.json()["has_more"] is True
    assert cursor_page.json()["next_cursor"] is not None


@pytest.mark.asyncio
async def test_list_categories_validates_orm_rows_with_generated_schema(client: AsyncClient):
    create_response = await client.post(
        "/categories/",
        json={"name": "Hardware", "slug": "hardware"},
        headers=TENANT_A_USER_1,
    )
    assert create_response.status_code == 201

    list_response = await client.get("/categories/", headers=TENANT_A_USER_1)

    assert list_response.status_code == 200
    assert list_response.json()["total"] == 1
    assert list_response.json()["items"][0]["name"] == "Hardware"

    cursor_response = await client.get("/categories/cursor", headers=TENANT_A_USER_1)

    assert cursor_response.status_code == 200
    assert cursor_response.json()["items"][0]["name"] == "Hardware"


@pytest.mark.asyncio
async def test_search_matches_enum_and_non_string_columns():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(SearchRecord.__table__.create)

    async with AsyncSession(engine) as session:
        session.add(
            SearchRecord(status=SearchStatus.PUBLISHED, reference=314159)
        )
        await session.commit()

        service = BaseService(SearchRecord)
        enum_matches = await session.scalars(
            service.apply_filters(select(SearchRecord), {"search": "published"})
        )
        numeric_matches = await session.scalars(
            service.apply_filters(select(SearchRecord), {"search": "314159"})
        )

        assert len(enum_matches.all()) == 1
        assert len(numeric_matches.all()) == 1

    await engine.dispose()
