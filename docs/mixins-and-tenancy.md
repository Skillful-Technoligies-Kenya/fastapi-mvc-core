# Mixins, Multi-Tenancy & Audit Tracking

`fastapi-mvc-core` provides SQLAlchemy 2.0 `Mapped` mixins that automatically activate cross-cutting query scoping, soft deletes, timestamps, and actor audit stamping at runtime.

## Composable `Mapped` Model Mixins

### 1. `TimestampMixin`
Adds timezone-aware UTC `created_at: Mapped[datetime]` and `updated_at: Mapped[datetime]` columns. Both fields are excluded from auto-generated `Create` and `Update` schemas (`SYSTEM_MANAGED_FIELDS`) while remaining visible in `Response` schemas.

### 2. `UserAuditMixin` (`created_by` & `updated_by`)
Adds nullable indexed `created_by: Mapped[int | None]` and `updated_by: Mapped[int | None]` columns:
- **Writes (`create`)**: `BaseService.before_add()` automatically populates `data.setdefault("created_by", ctx.user_id)` from `RequestContext`.
- **Updates (`update`)**: `BaseService.before_update()` automatically sets `data["updated_by"] = ctx.user_id` from `RequestContext`.
- **Schemas**: Both `created_by` and `updated_by` are included in `SYSTEM_MANAGED_FIELDS` (read-only in API responses, cannot be spoofed in `POST`/`PATCH` payloads) and exposed as optional query filters (`?created_by=42`).

### 3. `SoftDeleteMixin`
Adds a nullable indexed `deleted_at: Mapped[datetime | None]` column:
- **Reads (`get_all`, `get_cursor_page`, `get_by_id`)**: Automatically appends `WHERE deleted_at IS NULL`.
- **Deletes (`DELETE /{prefix}/{obj_id}`)**: Sets `obj.deleted_at = datetime.now(timezone.utc)` instead of issuing a SQL `DELETE`.
- **Hard Deletes (`DELETE /{prefix}/{obj_id}?hard_delete=true`)**: Bypasses soft-delete and permanently removes the row from the database.

### 4. `TenantMixin`
Adds a non-nullable indexed `tenant_id: Mapped[int]` column:
- **Writes (`create`)**: `BaseService.before_add()` automatically populates `data.setdefault("tenant_id", ctx.tenant_id)` from `RequestContext`.
- **Reads, Updates & Deletes**: `BaseService._base_query()` automatically appends `WHERE tenant_id == ctx.tenant_id`, guaranteeing cross-tenant isolation (`404 Not Found` if another tenant requests the ID).

### Combined Usage Example

```python
from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from fastapi_mvc_core import (
    SoftDeleteMixin,
    TenantMixin,
    TimestampMixin,
    UserAuditMixin,
)

class Base(DeclarativeBase):
    pass

class Project(Base, TimestampMixin, UserAuditMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
```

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
        Project,
        db_dependency=get_async_db,
        context_dependency=get_jwt_context,
    )
)
```

## Controlling Column Exposure in Dynamic Schemas

Control how `build_schemas_from_model` treats individual `mapped_column` attributes either via arguments or `info={...}`:

```python
class User(Base, TimestampMixin, UserAuditMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    # Excluded from Create, Update, Filter, AND Response schemas
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False, info={"exclude": True})
    # Included in Response schema, excluded from Create & Update payloads
    last_login_ip: Mapped[str | None] = mapped_column(String(45), nullable=True, info={"read_only": True})
```
