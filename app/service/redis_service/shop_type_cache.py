import json

from app.core.redis_const import REDIS_KEY_SHOP_TYPE_CACHE
from redis.asyncio import Redis


async def get_shop_type_cache(redis: Redis):
    """从缓存获取店铺类型列表。"""
    raw = await redis.get(REDIS_KEY_SHOP_TYPE_CACHE)
    if raw is None:
        return None
    return json.loads(raw)


async def set_shop_type_cache(redis: Redis, data: list):
    """设置店铺类型缓存（永久不过期）。"""
    await redis.set(REDIS_KEY_SHOP_TYPE_CACHE, json.dumps(data, ensure_ascii=False))
