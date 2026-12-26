import os
from pathlib import Path

import toml
from pydantic import BaseModel


class _Server(BaseModel):
    host: str
    port: int


class _DataBase(BaseModel):
    url: str
    echo: bool = False  # 是否打印sql(默认：false)
    pool_size: int = 50  # 连接池大小(默认：50)
    max_overflow: int = 20  # 允许的最大溢出连接数(默认：20)
    pool_timeout: int = 30  # 等待连接的最大时间(默认：30)
    pool_recycle: int = 1800  # 连接的最大存活时间(默认：1800)
    pool_pre_ping: bool = True  # 获取连接前检验连接存活性
    auto_migrate: bool = (
        False  # 开启数据库自动迁移，允许使用环境变量（auto_migrate）设置，环境变量优先
    )


class _Redis(BaseModel):
    redis_url: str
    redis_pwd: str
    pool_size: int = 20  # 最大连接数
    retry_on_timeout: bool = True  # 超时自动重试，生产必开
    socket_keepalive: bool = True  # 开启 TCP keepalive，防止防火墙静默断开
    health_check_interval: int = 30  # 定期发送 PING，回收死连接的时间间隔（秒）


class _Config(BaseModel):
    server: _Server
    database: _DataBase
    redis: _Redis


path = Path(__file__).with_name("config.toml")
if not path.exists():
    path = path.with_name("config.example.toml")
config = _Config(**toml.load(path))

# ============================================================
# 环境变量覆盖(优先级高于 toml)
# ============================================================
# 设计目的:
#   - 同一份 toml 既能用于本地开发(Windows),也能用于容器部署(Linux)
#   - 容器内通过环境变量注入"容器名"形式的连接地址
#   - 本地开发用 toml 里的 IP/127.0.0.1

# 1. AUTO_MIGRATE 覆盖 database.auto_migrate
_env_auto_migrate = os.getenv("AUTO_MIGRATE")
if _env_auto_migrate is not None:
    config.database.auto_migrate = _env_auto_migrate.strip().lower() in ("1", "true", "yes", "on")

# 2. DATABASE_URL 覆盖 database.url
#    容器内可用 dianping-mysql(容器名),本地可用 192.168.x.x 或 127.0.0.1
_env_db_url = os.getenv("DATABASE_URL")
if _env_db_url:
    config.database.url = _env_db_url

# 3. REDIS_URL 覆盖 redis.redis_url
#    容器内可用 dianping-redis,本地可用 IP
_env_redis_url = os.getenv("REDIS_URL")
if _env_redis_url:
    config.redis.redis_url = _env_redis_url

# 4. REDIS_PWD 覆盖 redis.redis_pwd
_env_redis_pwd = os.getenv("REDIS_PWD")
if _env_redis_pwd is not None:
    config.redis.redis_pwd = _env_redis_pwd

ServerConfig = config.server
DatabaseConfig = config.database
RedisConfig = config.redis
