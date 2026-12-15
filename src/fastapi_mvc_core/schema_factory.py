from dataclasses import dataclass
from typing import Any
from pydantic import BaseModel, ConfigDict, create_model
from sqlalchemy import inspect as sa_inspect

SYSTEM_MANAGED_FIELDS = {
    "id",
    "created_at",
    "updated_at",
    "created_by",
    "updated_by",
    "deleted_at",
    "tenant_id",
}


@dataclass(frozen=True)
class ModelSchemaBundle:
    create: type[BaseModel]
    update: type[BaseModel]
    filter: type[BaseModel]
    response: type[BaseModel]


def build_schemas_from_model(
    model: type[Any],
    *,
    exclude_fields: set[str] | None = None,
    read_only_fields: set[str] | None = None,
    system_fields: set[str] | None = None,
) -> ModelSchemaBundle:
    mapper = sa_inspect(model)
    model_name = model.__name__

    managed = system_fields if system_fields is not None else SYSTEM_MANAGED_FIELDS
    hidden = exclude_fields or set()
    non_writable = managed | (read_only_fields or set()) | hidden

    create_fields: dict[str, Any] = {}
    update_fields: dict[str, Any] = {}
    filter_fields: dict[str, Any] = {"search": (str | None, None)}
    response_fields: dict[str, Any] = {}

    for column in mapper.columns:
        name = column.key
        if name in hidden or column.info.get("exclude"):
            continue

        try:
            py_type = column.type.python_type
        except NotImplementedError:
            py_type = Any

        # 1. Response Schema
        if column.nullable:
            response_fields[name] = (py_type | None, None)
        else:
            response_fields[name] = (py_type, ...)

        # 2. Filter Schema
        if name not in {"deleted_at"} and py_type in (int, str, bool, float):
            filter_fields[name] = (py_type | None, None)

        # 3. Create & Update Schemas
        if name in non_writable or column.info.get("read_only"):
            continue

        has_default = column.default is not None or column.server_default is not None
        if column.nullable or has_default:
            default_val = (
                column.default.arg
                if (column.default and not callable(column.default.arg))
                else None
            )
            create_fields[name] = (py_type | None, default_val)
        else:
            create_fields[name] = (py_type, ...)

        update_fields[name] = (py_type | None, None)

    create_schema = create_model(f"{model_name}Create", **create_fields)
    update_schema = create_model(f"{model_name}Update", **update_fields)
    filter_schema = create_model(f"{model_name}Filter", **filter_fields)
    response_schema = create_model(
        f"{model_name}Response",
        __config__=ConfigDict(from_attributes=True),
        **response_fields,
    )

    return ModelSchemaBundle(
        create=create_schema,
        update=update_schema,
        filter=filter_schema,
        response=response_schema,
    )
