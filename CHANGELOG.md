# Changelog

All notable changes to `fastapi-mvc-core` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-15

### Added
- **SQLAlchemy 2.0 `Mapped` & `mapped_column` Typing**: Refactored all mixins (`TimestampMixin`, `SoftDeleteMixin`, `TenantMixin`, `UserAuditMixin`) and example/test models to use modern SQLAlchemy 2.0 typed `Mapped[...]` and `mapped_column(...)` annotations.
- **Actor Audit Tracking (`UserAuditMixin` & `created_by` / `updated_by`)**: Added `UserAuditMixin` (and included `created_by` / `updated_by` in `SYSTEM_MANAGED_FIELDS`) so `BaseService` automatically stamps `created_by = ctx.user_id` on creation and `updated_by = ctx.user_id` on updates.

## [0.1.0] - 2026-12-15

### Added
- **Schema Introspection (`build_schemas_from_model`)**: Dynamic Pydantic v2 `Create`, `Update`, `Filter`, and `Response` model synthesis from SQLAlchemy 2.0+ mappers.
- **Async Generic Service (`BaseService`)**: Non-blocking CRUD operations with `before_add`, `after_add`, `before_update`, `after_update`, `before_delete`, and `after_delete` lifecycle hooks.
- **Async Generic Controller (`BaseController`)**: HTTP `404` resolution, `check_access` policy hooks, and `before_create_request` validation hooks.
- **Router Factory & Registry (`scaffold_crud_router`, `create_crud_router`)**: One-line CRUD + cursor endpoint registration decoupled from any specific database engine or declarative base.
- **Composable Mixins**: `TimestampMixin`, `SoftDeleteMixin`, and `TenantMixin` with automatic query scoping and actor injection via `RequestContext`.
- **Pagination & Eager Loading**: Deterministic offset/limit pagination, constant-time keyset cursor pagination (`/cursor`), and dynamic `?include=rel1,rel2` eager loading (`joinedload` / `selectinload`).
