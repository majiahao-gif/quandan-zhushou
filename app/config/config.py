import os
import toml
from pydantic import BaseModel, Field

class _Server(BaseModel):
  host: str
  port: int

class _DataBase(BaseModel):
  url:str
  echo:bool = False     # 是否打印sql(默认：false)
  pool_size:int = 50  # 连接池大小(默认：50)
  max_overflow:int = 20  # 允许的最大溢出连接数(默认：20)
  pool_timeout:int = 30  # 等待连接的最大时间(默认：30)
  pool_recycle:int = 1800  # 连接的最大存活时间(默认：1800)
  pool_pre_ping:bool = True    # 获取连接前检验连接存活性  
  auto_migrate:bool = False    # 开启数据库自动迁移，允许使用环境变量（auto_migrate）设置，环境变量优先


class _Redis(BaseModel):
  redis_url :str
  redis_pwd :str
  pool_size:int = 20            # 最大连接数
  retry_on_timeout:bool = True      # 超时自动重试，生产必开
  socket_keepalive:bool = True      # 开启 TCP keepalive，防止防火墙静默断开
  health_check_interval:int = 30   # 定期发送 PING，回收死连接的时间间隔（秒）


class _Config(BaseModel):
  server: _Server
  database: _DataBase
  redis: _Redis

path = "app/config/config.toml"
config = _Config(**toml.load(path))

# 环境变量优先：允许通过 AUTO_MIGRATE 覆盖 database.auto_migrate
_config_env_auto_migrate = os.getenv("auto_migrate")
if _config_env_auto_migrate is not None:
    config.database.auto_migrate = _config_env_auto_migrate.strip().lower() in (
        "1", "true", "yes", "on"
    )

ServerConfig = config.server
DatabaseConfig = config.database
RedisConfig = config.redis
