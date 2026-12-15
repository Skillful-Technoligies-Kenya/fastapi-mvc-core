# Architecture & Lifecycle Execution Flow

`fastapi-mvc-core` implements a four-layer generic MVC architecture tailored for asynchronous FastAPI and SQLAlchemy 2.0+ services.

## Architectural Layers

```text
HTTP Request
     │
     ▼
┌───────────────────────────────────────────────────────────┐
│ 1. Router Layer (router_factory.py / crud_registry.py)    │
│    • Validates JSON payloads via dynamic Pydantic schemas │
│    • Parses query filters, pagination, and ?include=      │
│    • Injects AsyncSession & RequestContext via Depends()  │
└─────────────────────────────┬─────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────┐
│ 2. Controller Layer (BaseController)                      │
│    • Translates missing records into HTTP 404             │
│    • Runs before_create_request() & check_access()         │
│    • Wraps service results in PaginatedResponse envelopes │
└─────────────────────────────┬─────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────┐
│ 3. Service / Repository Layer (BaseService)               │
│    • Pure SQLAlchemy 2.0 async queries (select())         │
│    • Enforces TenantMixin & SoftDeleteMixin scoping       │
│    • Auto-stamps created_by & updated_by via UserAuditMixin│
│    • Executes before_* and after_* lifecycle hooks        │
│    • Builds joinedload / selectinload options             │
└─────────────────────────────┬─────────────────────────────┘
                              │
                              ▼
┌───────────────────────────────────────────────────────────┐
│ 4. Model & Schema Layer (SQLAlchemy + schema_factory.py)  │
│    • Introspects Mapped columns & column.info metadata    │
│    • Synthesizes Create, Update, Filter, Response models  │
└───────────────────────────────────────────────────────────┘
```

## Write Operation Execution Sequence (`PATCH /{prefix}/{obj_id}`)

1. **Schema Validation**: FastAPI validates the incoming JSON body against the auto-generated `<Model>Update` Pydantic schema (where every writable column is optional).
2. **Record Lookup & Authorization**: `BaseController.update()` calls `self.get_by_id()`, which queries `BaseService.get_by_id()` (scoped by `tenant_id` and `deleted_at IS NULL`). If found, `check_access(db, obj, "update", ctx)` runs.
3. **Pre-Update Hook & Actor Stamping**: `BaseService.update()` extracts `payload.model_dump(exclude_unset=True)`, passes it to `await self.before_update(db, obj, raw_data, ctx)` (which automatically sets `updated_by = ctx.user_id` if the model uses `UserAuditMixin`), and applies changes to the ORM instance.
4. **Persistence**: Mutated fields are committed via `await db.commit()` and refreshed via `await db.refresh(obj)`.
5. **Post-Update Hook**: `await self.after_update(db, obj, ctx)` executes side effects (e.g., audit logging, event publishing, cache invalidation) before returning the serialized `<Model>Response`.

## Design Principles

- **Database Agnostic**: The package never instantiates a global `engine` or `DeclarativeBase`. Every router receives your project's `db_dependency` callable.
- **SQLAlchemy 2.0 Native**: Built around `Mapped[T]` and `mapped_column(...)` annotations for full static type-checker compatibility (Mypy/Pyright).
- **Zero-Boilerplate by Default, Overridable by Design**: Register pure models with `scaffold_crud_router(Model, db_dependency=...)` first; introduce a custom `BaseService` or `BaseController` subclass only when an entity acquires domain-specific rules.
