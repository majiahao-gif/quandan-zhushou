import os

from fastapi import HTTPException, Request


def current_id(request: Request) -> int:
    return int(request.state.user["id"])


def require_admin(request: Request):
    allowed = os.getenv("ADMIN_USER_IDS", "").split(",")
    if str(current_id(request)) not in {uid.strip() for uid in allowed}:
        raise HTTPException(403, "需要运营权限")
