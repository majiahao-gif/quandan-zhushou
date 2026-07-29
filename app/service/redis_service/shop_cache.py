"""店铺相关 Redis 缓存服务。"""

import json

from app.core.redis_const import (
    REDIS_KEY_SHOP_CACHE,
    REDIS_KEY_SHOP_TYPE_ID_CACHE,
    CACHE_NULL_SHOP_CACHE_TTL,
    CACHE_NULL_SHOP_TYPE_CACHE_TTL,
    calc_shop_ttl,
    calc_shop_type_ttl
)
from app.core.logger import logger
from app.util.redis_hash_cache import get_hash_object, set_hash_object
from redis.asyncio import Redis

# 空值缓存哨兵(存 Redis 的字面量,读取时识别)
NULL_SENTINEL = "__null__"


async def delete_shop_cache(shop_id: int, redis: Redis):
    """删除店铺缓存。"""
    await redis.delete(f"{REDIS_KEY_SHOP_CACHE}:{shop_id}")

async def get_shop_cache(shop_id: int, redis: Redis):
    """从缓存获取店铺详情。"""
    return await get_hash_object(redis, f"{REDIS_KEY_SHOP_CACHE}:{shop_id}")

async def set_shop_type_cache(type_id: int, data: list, redis: Redis):
    """设置店铺类型缓存（list 转 JSON 字符串）。"""
    import json
    await redis.set(
        f"{REDIS_KEY_SHOP_TYPE_ID_CACHE}:{type_id}",
        json.dumps(data, ensure_ascii=False),
        ex=calc_shop_type_ttl()
    )

async def set_shop_type_null_cache(type_id: int, redis: Redis):
    """设置店铺类型空值缓存。"""
    await redis.set(
        f"{REDIS_KEY_SHOP_TYPE_ID_CACHE}:{type_id}",
        NULL_SENTINEL,
        ex=CACHE_NULL_SHOP_TYPE_CACHE_TTL
    )

async def get_shop_type_cache(type_id: int, redis: Redis):
    """从缓存获取店铺类型列表（返回 list）。

    哨兵机制:
    - None        → 无缓存
    - "__null__"  → 空值缓存(防穿透)
    - 合法 JSON   → 反序列化返回 list
    - 其他/解析失败 → 视为脏数据,返回 None(让上游查 DB)
    """
    raw = await redis.get(f"{REDIS_KEY_SHOP_TYPE_ID_CACHE}:{type_id}")
    if raw is None:
        return None
    # 哨兵 1:空值缓存(防穿透)
    if raw == NULL_SENTINEL:
        return [NULL_SENTINEL]
    # 哨兵 2:解析失败(脏数据/旧版本格式),视为无缓存
    try:
        result = json.loads(raw)
    except (json.JSONDecodeError, TypeError, ValueError) as e:
        logger.warning("店铺类型缓存数据格式错误,视为无缓存: type_id=%s err=%s", type_id, e)
        return None
    # 类型校验:必须返回 list
    if not isinstance(result, list):
        logger.warning("店铺类型缓存数据类型错误,期望 list: type_id=%s type=%s", type_id, type(result).__name__)
        return None
    return result

async def set_shop_cache(shop_id: int, data: dict, redis: Redis):
    """设置店铺缓存。"""
    await set_hash_object(redis, f"{REDIS_KEY_SHOP_CACHE}:{shop_id}", data, ex=calc_shop_ttl())

async def set_null_shop_cache(shop_id: int, data: dict, redis: Redis, ex: int = CACHE_NULL_SHOP_CACHE_TTL):
    """设置店铺空值缓存。"""
    await set_hash_object(redis, f"{REDIS_KEY_SHOP_CACHE}:{shop_id}", data, ex=ex)
