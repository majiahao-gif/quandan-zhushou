"""A single bounded connection pool per Uvicorn worker."""

from redis.asyncio import BlockingConnectionPool, Redis
from app.config.config import RedisConfig

_client: Redis | None = None


async def get_redis() -> Redis:
    global _client
    if _client is None:
        pool = BlockingConnectionPool.from_url(
            RedisConfig.redis_url,
            password=RedisConfig.redis_pwd,
            max_connections=RedisConfig.pool_size,
            timeout=5,
            socket_timeout=3,
            socket_connect_timeout=3,
            socket_keepalive=RedisConfig.socket_keepalive,
            health_check_interval=RedisConfig.health_check_interval,
            decode_responses=True,
        )
        _client = Redis(connection_pool=pool)
    return _client


async def close_redis():
    global _client
    if _client is not None:
        await _client.aclose(close_connection_pool=True)
        _client = None
