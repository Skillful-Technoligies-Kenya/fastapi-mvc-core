from collections.abc import Callable
from typing import Any
from fastapi import APIRouter
from fastapi_mvc_core.base_controller import BaseController
from fastapi_mvc_core.base_service import BaseService
from fastapi_mvc_core.context import RequestContext, default_context
from fastapi_mvc_core.router_factory import DbDependency, create_crud_router
from fastapi_mvc_core.schema_factory import ModelSchemaBundle, build_schemas_from_model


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
) -> APIRouter:
    model_name = model.__name__
    resolved_prefix = prefix or f"/{model.__tablename__}"
    resolved_tags = tags or [model_name]

    bundle = schemas or build_schemas_from_model(
        model,
        exclude_fields=exclude_fields,
        read_only_fields=read_only_fields,
    )

    resolved_service = service or BaseService(model)
    resolved_controller = controller or BaseController(
        service=resolved_service,
        resource_name=model_name,
    )

    return create_crud_router(
        prefix=resolved_prefix,
        tags=resolved_tags,
        controller=resolved_controller,
        db_dependency=db_dependency,
        create_schema=bundle.create,
        update_schema=bundle.update,
        response_schema=bundle.response,
        filter_schema=bundle.filter,
        context_dependency=context_dependency,
        enable_cursor_endpoint=enable_cursor_endpoint,
    )
