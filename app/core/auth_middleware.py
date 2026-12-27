"""
Token 鉴权中间件。

包含两个中间件，按注册顺序依次执行：

1. token_refresh_middleware —— 无差别放行，只做「顺手续期」
   - 登录/发验证码接口：「跳过，不需要」
   - 其他接口：「有 token 就验证并续期，没有就拉倒」
   - 不管有没有 token，永远不拦截请求

2. auth_required_middleware —— 拦截未登录的请求
   - 登录/发验证码接口：「跳过，不需要」
   - 其他接口：「request.state.user 没挂上？那就是没登录，拦回去」
   - 后续添加公开接口时，往 PUBLIC_PATHS 加路径即可

这样设计的好处：
- 用户逛公开页面时，只要带着 token，过期时间就会一直顺延
- 不会出现「用户还在浏览，token 先过期」的情况
- 公开接口和私密接口的区分只影响第二步，不影响第一步续期
"""

import os

from fastapi import Request
from redis.exceptions import RedisError

from app.core.redis_const import REDIS_KEY_USER_TOKEN
from app.db.init_redis import get_redis
from app.service.redis_service import user_cache
from app.util.response import Result

_SKIP_PATHS = {"/user/code", "/user/login"}
PUBLIC_PATHS = {
    "/assistant",
    "/assistant/assets/app.css",
    "/assistant/assets/ui.js",
    "/assistant/assets/app.js",
    "/blog/hot",
    "/shop-type/list",
    "/shop/of/type",
    "/shop/of/name",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/docs/oauth2-redirect",
}


def public_read(path):
    if path in PUBLIC_PATHS:
        return True
    return any(
        path.startswith(prefix) and path[len(prefix) :].isdigit()
        for prefix in ("/shop/", "/voucher/list/")
    ) or path.startswith("/media/blog/")


async def token_refresh_middleware(request: Request, call_next):
    """有 token 就刷新过期时间并挂载 user，没有就跳过，不阻塞任何请求。"""

    path = request.url.path

    # ---- 登录/发验证码：直接跳过，不处理 ----
    if path.rstrip("/") in _SKIP_PATHS:
        return await call_next(request)

    # ---- 没有 Authorization 头：跳过，不处理 ----
    token = request.headers.get("Authorization")
    if not token:
        return await call_next(request)
    # ---- 从 Redis 中查 token，验证是否有效 ----
    try:
        redis = await get_redis()
        if os.getenv("CLAIM_BASELINE") == "1":
            await redis.ping()
            user = await user_cache.get_user(token, redis)
            if user:
                key = f"{REDIS_KEY_USER_TOKEN}:{token}"
                await redis.hset(key, mapping=user)
                await redis.expire(key, 1800)
        else:
            user = await user_cache.refresh(token, redis)
    except RedisError:
        return Result.error("登录服务暂时不可用", status_code=503)
    if not user:  # token 不存在或已过期
        return await call_next(request)

    # ---- token 有效：刷新过期时间 + 挂载用户信息 ----
    request.state.user = user
    request.state.redis = redis
    return await call_next(request)


async def auth_required_middleware(request: Request, call_next):
    path = request.url.path.rstrip("/")
    if (
        request.method == "OPTIONS"
        or (request.method == "POST" and path in _SKIP_PATHS)
        or (request.method in {"GET", "HEAD"} and public_read(path))
    ):
        return await call_next(request)
    if getattr(request.state, "user", None) is None:
        return Result.error(msg="未登录或 token 已过期，请重新登录", status_code=401)
    return await call_next(request)
