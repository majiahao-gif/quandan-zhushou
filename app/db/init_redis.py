# -*- coding: UTF-8 -*-
from redis.asyncio import Redis, ConnectionPool
from redis.exceptions import RedisError

from app.config.config import RedisConfig
from app.core.logger import logger


# ---------- 延迟创建单例 ----------
_pool: ConnectionPool | None = None


async def get_redis() -> Redis | None:
    """线程/协程安全的单例 Redis 客户端。

    若 Redis 不可用，捕获异常并返回 ``None``，由业务层自行决定是否容错。
    """
    global _pool
    if _pool is None:
        try:
            _pool = ConnectionPool.from_url(
                RedisConfig.redis_url,
                password=RedisConfig.redis_pwd,
                max_connections=RedisConfig.pool_size,
                retry_on_timeout=RedisConfig.retry_on_timeout,
                socket_keepalive=RedisConfig.socket_keepalive,
                health_check_interval=RedisConfig.health_check_interval,
                decode_responses=True,      # 将redis默认的bytes转换为str
            )
        except Exception as exc:
            logger.error("redis 连接池创建失败：%s", exc)
            return None

    _redis = Redis(connection_pool=_pool)
    try:
        await _redis.ping()
        logger.info("redis链接池创建并连接成功")
    except (RedisError, Exception) as exc:
        logger.error("redis 连接失败，应用继续启动：%s", exc)
        return None
    return _redis


async def close_redis():
    """应用关闭时调用，释放连接池。Redis 不可用时也要保证幂等。"""
    global _pool
    if _pool:
        try:
            await _pool.disconnect()
        except Exception as exc:
            logger.warning("redis 释放连接池时出现异常：%s", exc)
        finally:
            _pool = None

    logger.info("redis链接池释放成功")
