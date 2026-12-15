# `fastapi-mvc-core`

[![CI](https://img.shields.io/badge/CI-pytest-blue.svg)](#testing)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0%2B-red.svg)](https://www.sqlalchemy.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A reusable, installable Python package for **FastAPI + Async SQLAlchemy 2.0+** projects that eliminates repetitive CRUD schemas, repositories, controllers, and routers. Define your SQLAlchemy models once and let the framework scaffold typed Pydantic v2 schemas, async services with lifecycle hooks, policy-aware controllers, and REST endpoints automatically.

---

## Documentation Index

- **[Architecture & Lifecycle Execution Flow](docs/architecture.md)** — Layer responsibilities, request lifecycle diagrams, and design principles.
- **[Lifecycle Hooks & Authorization Policies](docs/hooks-and-policies.md)** — Customizing `BaseService` (`before_add`, `after_update`, `before_delete`) and `BaseController` (`check_access`, `before_create_request`).
- **[Mixins, Multi-Tenancy & Soft Deletes](docs/mixins-and-tenancy.md)** — Automatic `tenant_id` isolation, non-destructive `deleted_at` deletions, timestamps, and `RequestContext` integration.
- **[Pagination, Filtering & Async Eager Loading](docs/pagination-and-loading.md)** — Offset vs. cursor pagination, dynamic `?search=` / column filters, and preventing `MissingGreenlet` with `?include=`.
- **[API Reference](docs/api-reference.md)** — Complete signatures and configuration options for every exported class and helper.

---

## Installation

Install directly from this Git repository or a local clone across any of your FastAPI projects:

```bash
# Install directly from Git
pip install "fastapi-mvc-core @ git+https://github.com/Skillful-Technoligies-Kenya/fastapi-mvc-core.git"

# Or install locally in editable mode
git clone <your-repo-url>
pip install -e ./fastapi-mvc-core

# Install with test & demo server dependencies
pip install -e "./fastapi-mvc-core[dev]"
```

---

## 60-Second Quickstart

`fastapi-mvc-core` is **database-session agnostic**—plug in your project's own `Base` declarative class and `get_async_db` dependency:

```python
from fastapi import FastAPI
from sqlalchemy import Boolean, Column, Integer, String
from sqlalchemy.orm import DeclarativeBase
from fastapi_mvc_core import (
    SoftDeleteMixin,
    TenantMixin,
    TimestampMixin,
    scaffold_crud_router,
)

class Base(DeclarativeBase):
    pass

class Product(Base, TimestampMixin, SoftDeleteMixin, TenantMixin):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

app = FastAPI(title="My Service")

# Auto-generates Create/Update/Filter/Response schemas, Service, Controller, and Routes
app.include_router(
    scaffold_crud_router(Product, db_dependency=get_async_db)
)
```

### Endpoints Generated Automatically

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/products/` | Create record (auto-injects `tenant_id` from `RequestContext`) |
| `GET` | `/products/` | Offset-paginated list with `?skip=`, `?limit=`, `?sort_by=`, `?descending=`, `?include=`, `?search=`, and column filters |
| `GET` | `/products/cursor` | Keyset cursor-paginated list (`?cursor=`, `?limit=`, `?include=`) |
| `GET` | `/products/{obj_id}` | Fetch single record by primary key with optional `?include=` eager loading |
| `PATCH` | `/products/{obj_id}` | Partial update (`exclude_unset=True`) |
| `DELETE` | `/products/{obj_id}` | Soft-delete (`deleted_at = now()`) or permanent delete (`?hard_delete=true`) |

---

## Running Tests & Demo App

```bash
# Run the full async pytest suite
pytest -v

# Start the interactive demo application
uvicorn examples.demo_app:app --reload
```
