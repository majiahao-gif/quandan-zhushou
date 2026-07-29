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

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from app.util.response import Result
from app.core.logger import logger
from app.db.init_redis import get_redis
from app.service.redis_service import user_cache


# ============================================================
# 两个中间件共享的放行路径
# ============================================================
# 这些路径既不需要续期 token，也不需要鉴权。
# 因为是 set，后续可以随时加新路径。
# 注意：不要写 /api 前缀，因为客户端可能用 /api/xxx 也可能用 /xxx；
# 这里用裸路径，前后都能命中（startwith 匹配）。
_SKIP_PATHS = {"/user/code", "/user/login"}


# ============================================================
# 第一个中间件：Token 续期
# ============================================================
# 职责：有 token 就验证并续期，没有就跳过，永远不拦请求。
#       验证通过后把用户信息挂到 request.state.user 上，
#       供后面的中间件和路由使用。
# ============================================================

async def token_refresh_middleware(request: Request, call_next):
    """有 token 就刷新过期时间并挂载 user，没有就跳过，不阻塞任何请求。"""

    path = request.url.path

    # ---- 登录/发验证码：直接跳过，不处理 ----
    for prefix in _SKIP_PATHS:
        if path.startswith(prefix):
            return await call_next(request)

    # ---- 没有 Authorization 头：跳过，不处理 ----
    token = request.headers.get("Authorization")
    if not token:
        return await call_next(request)
    logger.info("Authorization 头: %s", token)
    # ---- 从 Redis 中查 token，验证是否有效 ----
    redis = await get_redis()
    user = await user_cache.get_user(token, redis)
    if not user:                       # token 不存在或已过期
        return await call_next(request)

    # ---- token 有效：刷新过期时间 + 挂载用户信息 ----
    request.state.user = user
    logger.info("刷新 token 过期时间: %s", request.state.user)
    await user_cache.set_user(token, user, redis,60*30)
    return await call_next(request)


# ============================================================
# 第二个中间件：登录校验
# ============================================================
# 职责：除了登录/发验证码/公开接口外，其他所有接口都需要登录。
#       检查 request.state.user 有没有被上一个中间件挂上去，
#       没有就返回 401，有就放行。
#
# PUBLIC_PATHS：公开接口路径前缀集合，可以从外部追加。
#   例：from app.core.auth_middleware import PUBLIC_PATHS
#       PUBLIC_PATHS.add("/shop/list")
# ============================================================

PUBLIC_PATHS = set([
    "/blog/hot",
    "/shop-type/list",
    "/shop/of/type",
    "/shop",
    "/voucher/list",
    "/docs",
    "/openapi.json"
    ])

async def auth_required_middleware(request: Request, call_next):
    """校验是否已登录，未登录返回 401，已登录放行。"""

    path = request.url.path

    # ---- 登录、发验证码、公开接口 → 不校验 ----
    for prefix in _SKIP_PATHS | PUBLIC_PATHS:
        if path.startswith(prefix):
            return await call_next(request)

    # ---- 需要登录的接口：检查是否挂载了 user ----
    user = getattr(request.state, "user", None)
    if user is None:
        logger.warning("未登录请求被拦截: method=%s path=%s", request.method, path)
        return Result.error(msg="未登录或 token 已过期，请重新登录",status_code=401)

    # ---- 已登录，放行 ----
    return await call_next(request)
