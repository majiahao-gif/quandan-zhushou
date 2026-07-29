from app.util.redis_hash_cache import get_hash_object, set_hash_object
from redis.asyncio import Redis
from app.core.redis_const import REDIS_KEY_SHOP_CACHE, CACHE_SHOP_TTL, CACHE_NULL_SHOP_CACHE_TTL


async def delete_shop_cache(shop_id: int, redis: Redis):
    """删除店铺缓存。"""
    await redis.delete(f"{REDIS_KEY_SHOP_CACHE}:{shop_id}")

async def get_shop_cache(shop_id: int, redis: Redis):
    """从缓存获取店铺详情。"""
    return await get_hash_object(redis, f"{REDIS_KEY_SHOP_CACHE}:{shop_id}")

async def set_shop_cache(shop_id: int, data: dict, redis: Redis):
    """设置店铺缓存。"""
    await set_hash_object(redis, f"{REDIS_KEY_SHOP_CACHE}:{shop_id}", data, ex=CACHE_SHOP_TTL)

async def set_null_shop_cache(shop_id: int, data: dict, redis: Redis, ex: int = CACHE_NULL_SHOP_CACHE_TTL):
    """设置店铺空值缓存。"""
    await set_hash_object(redis, f"{REDIS_KEY_SHOP_CACHE}:{shop_id}", data, ex=ex)
