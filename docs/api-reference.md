# API Reference

## `scaffold_crud_router`

```python
def scaffold_crud_router(
    model: type[Any],
    *,
    db_dependency: DbDependency,
    prefix: str | None = None,
    tags: list[str] | None = None,
    service: BaseService | None = None,
    controller: BaseController | None = None,
    schemas: ModelSchemaBundle | None = None,
    exclude_fields: set[str] | None = None,
    read_only_fields: set[str] | None = None,
    context_dependency: Callable[..., RequestContext] = default_context,
    enable_cursor_endpoint: bool = True,
) -> APIRouter
```

- **`model`**: SQLAlchemy declarative model class.
- **`db_dependency`**: FastAPI dependency yielding an `AsyncSession`.
- **`prefix`**: URL prefix (defaults to `f"/{model.__tablename__}"`).
- **`tags`**: OpenAPI tags (defaults to `[model.__name__]`).
- **`service`**: Optional custom `BaseService` instance. If `controller` is passed, `controller.service` is used.
- **`controller`**: Optional custom `BaseController` instance.
- **`schemas`**: Optional `ModelSchemaBundle` override (useful when extending `Response` schemas with nested relationships).
- **`exclude_fields`**: Column names omitted from all generated schemas.
- **`read_only_fields`**: Column names included in `Response` but excluded from `Create` and `Update`.
- **`context_dependency`**: FastAPI dependency returning a `RequestContext`.
- **`enable_cursor_endpoint`**: Registers `GET {prefix}/cursor` when `True`.

The create and update endpoints accept `?include=relation1,relation2` to eager-load
relationships included in their response schema.

---

## `build_schemas_from_model`

```python
SYSTEM_MANAGED_FIELDS = {
    "id",
    "created_at",
    "updated_at",
    "created_by",
    "updated_by",
    "deleted_at",
    "tenant_id",
}

def build_schemas_from_model(
    model: type[Any],
    *,
    exclude_fields: set[str] | None = None,
    read_only_fields: set[str] | None = None,
    system_fields: set[str] | None = None,
) -> ModelSchemaBundle
```

Returns a frozen `ModelSchemaBundle(create, update, filter, response)` containing dynamically synthesized Pydantic v2 `BaseModel` classes.

---

## Mixins (`fastapi_mvc_core.mixins`)

- **`TimestampMixin`**: `created_at: Mapped[datetime]`, `updated_at: Mapped[datetime]`
- **`UserAuditMixin`**: `created_by: Mapped[int | None]`, `updated_by: Mapped[int | None]`
- **`SoftDeleteMixin`**: `deleted_at: Mapped[datetime | None]`
- **`TenantMixin`**: `tenant_id: Mapped[int]`

---

## `BaseService[ModelType, CreateSchemaType, UpdateSchemaType]`

- **Class Attributes**:
  - `default_includes: tuple[str, ...] = ()` — Relationships loaded automatically on every query.
- **Query Methods**:
  - `await create(db, payload, ctx=None) -> ModelType`
  - `await get_all(db, *, skip=0, limit=100, sort_by="id", descending=False, include=None, filters=None, ctx=None) -> tuple[list[ModelType], int]`
  - `await get_cursor_page(db, *, cursor=None, limit=50, include=None, filters=None, ctx=None) -> tuple[list[ModelType], int | None, bool]`
  - `await get_by_id(db, obj_id, *, include=None, ctx=None) -> ModelType | None`
  - `await update(db, obj, payload, ctx=None) -> ModelType`
  - `await delete(db, obj, *, hard_delete=False, ctx=None) -> None`
- **Overridable Hooks**:
  - `apply_filters(stmt, filters) -> Select`
  - `await before_add(db, data, ctx) -> dict[str, Any]` (auto-populates `tenant_id` and `created_by`)
  - `await after_add(db, obj, ctx) -> ModelType`
  - `await before_update(db, obj, data, ctx) -> dict[str, Any]` (auto-populates `updated_by`)
  - `await after_update(db, obj, ctx) -> ModelType`
  - `await before_delete(db, obj, ctx) -> None`
  - `await after_delete(db, obj, ctx) -> None`

---

## `BaseController[ModelType, CreateSchemaType, UpdateSchemaType, ResponseSchemaType, ServiceType]`

- **Constructor**: `BaseController(service: ServiceType, resource_name: str = "Resource")`
- **Overridable Hooks**:
  - `async check_access(db, obj, action, ctx) -> None`
  - `async before_create_request(db, payload, ctx) -> CreateSchemaType`
- **Handlers**:
  - `await create(db, payload, ctx=None) -> ModelType`
  - `await get_all(db, *, skip=0, limit=100, sort_by="id", descending=False, include=None, filters=None, ctx=None) -> PaginatedResponse[ResponseSchemaType]`
  - `await get_cursor_page(db, *, cursor=None, limit=50, include=None, filters=None, ctx=None) -> CursorPaginatedResponse[ResponseSchemaType]`
  - `await get_by_id(db, obj_id, *, include=None, ctx=None) -> ModelType`
  - `await update(db, obj_id, payload, ctx=None) -> ModelType`
  - `await delete(db, obj_id, *, hard_delete=False, ctx=None) -> dict[str, str]`
