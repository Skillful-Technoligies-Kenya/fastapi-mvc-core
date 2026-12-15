# Mixins, Multi-Tenancy & Soft Deletes

`fastapi-mvc-core` inspects your SQLAlchemy model inheritance at runtime and automatically activates cross-cutting query and persistence behaviors.

## Composable Model Mixins

### 1. `TimestampMixin`
Adds timezone-aware UTC `created_at` and `updated_at` columns. Both fields are automatically excluded from auto-generated `Create` and `Update` schemas (`SYSTEM_MANAGED_FIELDS`) while remaining visible in `Response` schemas.

### 2. `SoftDeleteMixin`
Adds a nullable indexed `deleted_at` column (`DateTime(timezone=True)`):
- **Reads (`get_all`, `get_cursor_page`, `get_by_id`)**: Automatically appends `WHERE deleted_at IS NULL`.
- **Deletes (`DELETE /{prefix}/{obj_id}`)**: Sets `obj.deleted_at = datetime.now(timezone.utc)` instead of issuing a SQL `DELETE`.
- **Hard Deletes (`DELETE /{prefix}/{obj_id}?hard_delete=true`)**: Bypasses soft-delete and permanently removes the row from the database.

### 3. `TenantMixin`
Adds a non-nullable indexed `tenant_id` column (`Integer`):
- **Writes (`create`)**: `BaseService.before_add()` automatically populates `data.setdefault("tenant_id", ctx.tenant_id)` from `RequestContext`.
- **Reads, Updates & Deletes**: `BaseService._base_query()` automatically appends `WHERE tenant_id == ctx.tenant_id`, guaranteeing cross-tenant isolation (`404 Not Found` if another tenant requests the ID).

## Customizing `RequestContext` (JWT / OAuth Integration)

By default, `scaffold_crud_router` uses `default_context`, which reads `X-User-Id`, `X-Tenant-Id`, and `X-Roles` headers. In production, pass your own FastAPI dependency via `context_dependency`:

```python
from fastapi import Depends
from fastapi_mvc_core import RequestContext, scaffold_crud_router

async def get_jwt_context(
    current_user: User = Depends(get_current_authenticated_user),
) -> RequestContext:
    return RequestContext(
        user_id=current_user.id,
        tenant_id=current_user.organization_id,
        roles=tuple(current_user.roles),
    )

app.include_router(
    scaffold_crud_router(
        Invoice,
        db_dependency=get_async_db,
        context_dependency=get_jwt_context,
    )
)
```

## Controlling Column Exposure in Dynamic Schemas

You can control how `build_schemas_from_model` treats individual columns either via arguments or directly on the SQLAlchemy `Column(..., info={...})`:

```python
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, nullable=False)
    # Excluded from Create, Update, Filter, AND Response schemas
    password_hash = Column(String, nullable=False, info={"exclude": True})
    # Included in Response schema, excluded from Create & Update payloads
    last_login_ip = Column(String, nullable=True, info={"read_only": True})
```
