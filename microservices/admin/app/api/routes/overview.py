import asyncio
from collections import Counter

from fastapi import APIRouter, Depends

from app.api.dependencies import get_upstreams
from app.clients.upstream import Upstreams, call
from app.core.security import CurrentUser, require_admin

router = APIRouter(tags=["overview"])


@router.get("/overview")
async def overview(admin: CurrentUser = Depends(require_admin), upstreams: Upstreams = Depends(get_upstreams)):
    async def count(**params) -> int:
        return (await call(upstreams.users, "GET", "/users", params={"limit": 1, **params}))["total"]

    total, active, admins, models = await asyncio.gather(
        count(), count(is_active=True), count(role="admin"),
        call(upstreams.models, "GET", "/api/v1/models", token=admin.token),
    )
    return {
        "users": {"total": total, "active": active, "inactive": total - active, "admins": admins},
        "models": {
            "total": len(models),
            "active": sum(1 for m in models if m["is_active"]),
            "health": dict(Counter(m["health"]["status"] for m in models)),
            "by_provider": dict(Counter(m["provider"] for m in models)),
        },
    }
