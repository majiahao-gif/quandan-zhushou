__all__ = ["app"]

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.core.logger import logger
from app.core.auth_middleware import token_refresh_middleware, auth_required_middleware
from app.config.config import DatabaseConfig
from app.db import create_tables, shotdown_tables
from app.db.migrate import auto_migrate
from app.router import app_router
from app.db.init_redis import get_redis,close_redis

# ------------- 创建生命周期
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 创建数据库连接池并创建全部的表
    await create_tables()
    # 根据配置决定是否自动补齐缺失列
    if DatabaseConfig.auto_migrate:
        await auto_migrate()
     # 创建redis连接
    await get_redis()
    yield
    # 关闭redis连接
    await close_redis()
    # 关闭数据库连接池
    await shotdown_tables()

app = FastAPI(
    title="dainping",
    version="1.0.0",
    description="dainping api",
    lifespan=lifespan,
  )

# ------------- CORS跨域处理配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 在生产环境中应该设置具体的域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 鉴权中间件(先注册 → 内层 → 后跑:只是 401 拦截)
app.middleware("http")(auth_required_middleware)

# 刷新中间件(后注册 → 外层 → 先跑:挂 user 到 request.state)
app.middleware("http")(token_refresh_middleware)

# ------------- 请求日志中间件
@app.middleware("http")
async def request_log_middleware(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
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
    return JSONResponse(
        status_code=500,
        content={"msg": "服务器异常请稍后重试", "code": 500}
    )

# 统一处理请求数据异常
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"msg": exc.errors(), "code": 422}
    )

# ------------- 注册后端的统一路由
app.include_router(app_router)