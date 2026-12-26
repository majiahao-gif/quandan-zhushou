__all__ = ["app"]

import asyncio
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config.config import DatabaseConfig
from app.core.auth_middleware import auth_required_middleware, token_refresh_middleware
from app.core.logger import logger
from app.db import create_tables, shotdown_tables
from app.db.init_redis import close_redis, get_redis
from app.db.migrate import auto_migrate
from app.router import app_router
from app.service import flash
from app.service.claim_model import close_model
from app.core.compact_http import CompactHTTP
from app.service import inference

_compact = os.getenv("VOUCHER_COMPACT_HTTP", "0") == "1" and os.getenv("CLAIM_BASELINE") != "1"


# ------------- 创建生命周期
@asynccontextmanager
async def lifespan(app: FastAPI):
    worker = None
    try:
        # Multiple Uvicorn processes can otherwise race on the first CREATE TABLE.
        schema_lock = create_async_engine(DatabaseConfig.url, poolclass=NullPool)
        async with schema_lock.connect() as conn:
            acquired = await conn.scalar(text("SELECT GET_LOCK('hmdp_schema', 60)"))
            if not acquired:
                raise RuntimeError("数据库建表锁等待超时")
            try:
                if DatabaseConfig.auto_migrate:
                    await auto_migrate()
                else:
                    await create_tables()
            finally:
                await conn.execute(text("SELECT RELEASE_LOCK('hmdp_schema')"))
        redis = await get_redis()
        await redis.ping()
        await flash.create_group(redis)
        if os.getenv("FLASH_WORKER", "1") == "1":
            await flash.preload(redis)
            worker = asyncio.create_task(flash.consume(redis))
        if inference.configured() and os.getenv("VOUCHER_POOL", "0") == "1":
            app.state.voucher_pool = inference.make_pool()
        yield
    finally:
        pool = getattr(app.state, "voucher_pool", None)
        if pool is not None:
            app.state.voucher_pool = None
            await pool.aclose()
        if worker:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        await close_model()
        await close_redis()
        await shotdown_tables()


app = FastAPI(
    title="dianping",
    version="1.0.0",
    description="dianping api",
    lifespan=lifespan,
)


async def inference_request_id(request: Request, call_next):
    response = await call_next(request)
    if hasattr(request.state, "inference_id"):
        response.headers["X-Inference-ID"] = request.state.inference_id
    return response


if not _compact:
    app.middleware("http")(inference_request_id)

# ------------- CORS跨域处理配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 在生产环境中应该设置具体的域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
_baseline = os.getenv("CLAIM_BASELINE") == "1"
if _baseline:
    app.middleware("http")(auth_required_middleware)
    app.middleware("http")(token_refresh_middleware)


# ------------- 请求日志中间件
async def request_log_middleware(request: Request, call_next):
    start_time = time.time()
    if _baseline:
        response = await call_next(request)
    else:
        # Preserve the existing refresh -> authorization order without two extra
        # BaseHTTPMiddleware tasks and their response streams.
        async def authorize(req):
            return await auth_required_middleware(req, call_next)

        response = await token_refresh_middleware(request, authorize)
    cost_ms = round((time.time() - start_time) * 1000, 2)
    client_ip = request.client.host if request.client else "unknown"

    logger.info(
        "method=%s path=%s status_code=%s cost_ms=%s client_ip=%s",
        request.method,
        request.url.path,
        response.status_code,
        cost_ms,
        client_ip,
    )
    return response


if _compact:
    app.add_middleware(
        CompactHTTP,
        refresh=token_refresh_middleware,
        authorize=auth_required_middleware,
        logger=logger,
    )
else:
    app.middleware("http")(request_log_middleware)


# ------------- 异常处理
# 统一处理返回异常(HttpException)
@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"msg": exc.detail, "code": exc.status_code},
    )


# 统一处理服务器异常(Exception)
@app.exception_handler(Exception)
async def server_exception_handler(request: Request, exc: Exception):
    logger.exception("请求失败 %s", request.url.path)
    return JSONResponse(status_code=500, content={"msg": "服务器异常请稍后重试", "code": 500})


# 统一处理请求数据异常
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "msg": jsonable_encoder(
                [{k: e[k] for k in ("loc", "msg", "type")} for e in exc.errors()]
            ),
            "code": 422,
        },
    )


@app.exception_handler(RedisError)
async def redis_unavailable(request: Request, exc: RedisError):
    logger.error("Redis unavailable on %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(status_code=503, content={"msg": "Redis 服务暂不可用", "code": 503})


# ------------- 注册后端的统一路由
app.include_router(app_router)
