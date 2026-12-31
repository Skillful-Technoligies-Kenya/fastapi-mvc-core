# Pagination, Filtering & Async Eager Loading

## Dual Pagination Modes

### 1. Deterministic Offset Pagination (`GET /{prefix}/`)
Ideal for admin dashboards and UI tables requiring total counts and page jumping:

```http
GET /items/?skip=20&limit=10&sort_by=created_at&descending=true
```

Response envelope (`PaginatedResponse[T]`):
```json
{
  "total": 42,
  "skip": 20,
  "limit": 10,
  "has_more": true,
  "items": [...]
}
```
> **Note:** `BaseService.get_all()` always applies an explicit `ORDER BY` clause (`sort_by`, defaulting to `id`) so rows never shift unpredictably between pages.

### 2. Constant-Time Keyset Cursor Pagination (`GET /{prefix}/cursor`)
Ideal for infinite-scroll feeds and large tables where `OFFSET` scans degrade performance:

```http
GET /items/cursor?limit=25
# Next page using next_cursor from previous response:
GET /items/cursor?cursor=1025&limit=25
```

Response envelope (`CursorPaginatedResponse[T]`):
```json
{
  "limit": 25,
  "next_cursor": 1050,
  "has_more": true,
  "items": [...]
}
```
> Cursor queries fetch `limit + 1` rows ordered by `id ASC` to determine `has_more` without running an expensive `SELECT COUNT(*)`.

---

## Dynamic Query Filtering & Full-Text Search

`build_schemas_from_model` generates a `<Model>Filter` Pydantic query model containing:
- `search: str | None = None` — Automatically builds a case-insensitive `OR` across every mapped column after casting its value to text, so enum and non-string values can match too. Matching a non-string column uses the database's text representation.
- Every scalar column (`int`, `str`, `bool`, `float`) as an optional exact-match query parameter (e.g., `?is_active=true&category_id=3&created_by=42`).

Override `BaseService.apply_filters(stmt, filters)` to add range filters (`min_price`, `created_after`) or custom SQL expressions.

---

## Safe Async Relationship Eager Loading (`?include=`)

In Async SQLAlchemy 2.0, implicit lazy loading raises `sqlalchemy.exc.MissingGreenlet` when Pydantic serializes relationships.

### Recommended Model Configuration
Always define `Mapped` relationships with `lazy="raise_on_sql"` and configure your `async_sessionmaker` with `expire_on_commit=False`:

```python
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), nullable=False)

    category: Mapped["Category"] = relationship(
        "Category", back_populates="items", lazy="raise_on_sql"
    )
```

### Requesting Relationships Dynamically
Pass comma-separated relationship names via `?include=`:

```http
GET /items/15?include=category,tags
```

`BaseService._build_load_options()` inspects the relationship direction automatically:
- **`MANYTOONE` / `ONETOONE`** (`item.category`) → uses `joinedload()` (single SQL `LEFT OUTER JOIN`).
- **`ONETOMANY` / `MANYTOMANY`** (`category.items`) → uses `selectinload()` (single batched `SELECT ... WHERE id IN (...)` query, avoiding Cartesian product row explosion).

You can also set `default_includes = ("category",)` on a `BaseService` subclass to always load specific relationships without requiring `?include=`.
