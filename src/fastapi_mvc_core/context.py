from dataclasses import dataclass
from fastapi import Header


@dataclass(frozen=True)
class RequestContext:
    user_id: int | None = None
    tenant_id: int | None = None
    roles: tuple[str, ...] = ()

    @property
    def is_admin(self) -> bool:
        return "admin" in self.roles


def default_context(
    x_user_id: int | None = Header(default=None),
    x_tenant_id: int | None = Header(default=None),
    x_roles: str | None = Header(default=None),
) -> RequestContext:
    parsed_roles = (
        tuple(r.strip() for r in x_roles.split(",") if r.strip()) if x_roles else ()
    )
    return RequestContext(
        user_id=x_user_id,
        tenant_id=x_tenant_id,
        roles=parsed_roles,
    )
