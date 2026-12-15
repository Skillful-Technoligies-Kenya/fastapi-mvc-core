# Lifecycle Hooks & Authorization Policies

Instead of rewriting CRUD queries for every entity, subclass `BaseService` or `BaseController` and override only the hooks your domain requires.

## Service Lifecycle Hooks (`BaseService`)

Every write operation exposes asynchronous `before_*` and `after_*` hooks receiving `(db, ..., ctx)`:

| Hook Method | Signature | Typical Use Cases |
| :--- | :--- | :--- |
| `before_add` | `async (db, data: dict, ctx) -> dict` | Normalize strings, generate slugs, stamp `created_by = ctx.user_id`, inject `tenant_id` |
| `after_add` | `async (db, obj: Model, ctx) -> Model` | Emit domain events, enqueue background jobs, write creation audit logs |
| `before_update` | `async (db, obj: Model, data: dict, ctx) -> dict` | Enforce state-machine transitions, prevent modifying locked fields, compute derived columns |
| `after_update` | `async (db, obj: Model, ctx) -> Model` | Invalidate caches, notify subscribers, log field diffs |
| `before_delete` | `async (db, obj: Model, ctx) -> None` | Block deletion if business invariants fail (e.g., active subscriptions or open invoices) |
| `after_delete` | `async (db, obj: Model, ctx) -> None` | Clean up external storage objects or revoke downstream permissions |

### Example: Custom Service Hooks

```python
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi_mvc_core import BaseService, RequestContext

class InvoiceService(BaseService[Invoice, Any, Any]):
    def __init__(self):
        super().__init__(Invoice)

    async def before_add(
        self, db: AsyncSession, data: dict[str, Any], ctx: RequestContext | None
    ) -> dict[str, Any]:
        data = await super().before_add(db, data, ctx)
        if ctx and ctx.user_id:
            data["issued_by"] = ctx.user_id
        return data

    async def before_delete(
        self, db: AsyncSession, obj: Invoice, ctx: RequestContext | None
    ) -> None:
        if obj.status == "PAID":
            raise ValueError("Paid invoices cannot be deleted.")
```

## Controller Authorization & Request Hooks (`BaseController`)

`BaseController` sits at the HTTP boundary and is responsible for access control and translating domain exceptions into HTTP status codes.

### Enforcing Row-Level Authorization with `check_access`

`check_access(db, obj, action, ctx)` is invoked automatically on `read`, `update`, and `delete` operations (`action` is `"read"`, `"update"`, or `"delete"`):

```python
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi_mvc_core import BaseController, RequestContext

class InvoiceController(BaseController[Invoice, Any, Any, Any, InvoiceService]):
    def __init__(self):
        super().__init__(service=InvoiceService(), resource_name="Invoice")

    async def check_access(
        self,
        db: AsyncSession,
        obj: Invoice,
        action: str,
        ctx: RequestContext | None,
    ) -> None:
        if action in {"update", "delete"}:
            if not ctx or (not ctx.is_admin and obj.issued_by != ctx.user_id):
                raise HTTPException(
                    status_code=403,
                    detail="Only the issuer or an admin can modify this invoice.",
                )
```

### Translating Domain Errors to HTTP Status Codes

If a `BaseService` hook raises a domain exception (such as `ValueError`), catch it in your `BaseController` subclass and convert it into an `HTTPException`:

```python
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
```
