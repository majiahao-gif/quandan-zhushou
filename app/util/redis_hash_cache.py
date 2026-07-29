"""Redis Hash 对象缓存工具。

将 Python 对象（dict）存入 Redis Hash，同时设置过期时间。
适用于缓存用户信息、配置等结构化数据。
"""

import json
from typing import Any

from app.core.logger import logger
from redis.asyncio import Redis


async def set_hash_object(
    redis: Redis,
    key: str,
    data: dict[str, Any],
    *,
    ex: int | None = None,
) -> None:
    """将对象整体存入 Redis Hash，可选择设置过期时间。

    每个 dict 字段对应 Hash 的一个 field，支持多层嵌套（自动 JSON 序列化）。
    不传 ex 则永久不过期，传 ex 则到期自动删除。

    Args:
        redis: Redis 异步客户端。
        key: Redis key。
        data: 要缓存的对象字典。
        ex: 过期秒数，默认 None（永久不过期）。

    Example:
        >>> await set_hash_object(
        ...     redis, "user:1001",
        ...     {"name": "张三", "age": 25, "addr": {"city": "北京"}},
        ...     ex=3600,
        ... )
    """
    # 将 dict 中所有 value 转为字符串，以便 Redis Hash 存储
    mapping: dict[str, str | bytes] = {}
    for field, value in data.items():
        if value is None:
            continue
        if isinstance(value, (str, bytes)):
            mapping[field] = value
        else:
            # 嵌套结构用 JSON 序列化，保持原样
            mapping[field] = json.dumps(value, ensure_ascii=False)

    # 空字典哨兵：写入一个特殊字段标记空值缓存（用于防穿透）
    # 这样即使 data={} 也能写入 Redis,set_null_shop_cache 不会失效
    if not mapping:
        mapping = {"__null__": "1"}

    await redis.hset(key, mapping=mapping)  # type: ignore[arg-type]
    if ex is not None:
        await redis.expire(key, ex)
        logger.info("hash 对象写入成功: key=%s fields=%d ex=%d", key, len(mapping), ex)
    else:
        logger.info("hash 对象写入成功: key=%s fields=%d (永久不过期)", key, len(mapping))


async def get_hash_object(
    redis: Redis,
    key: str,
    *fields: str,
) -> dict[str, Any] | None:
    """从 Redis Hash 取出对象。

    Args:
        redis: Redis 异步客户端。
        key: Redis key。
        *fields: 要获取的字段名。不传则获取全部字段。

    Returns:
        None（key 不存在时）或字段值字典。

    Example:
        >>> user = await get_hash_object(redis, "user:1001")
        >>> name = await get_hash_object(redis, "user:1001", "name")
    """
    if fields:
        values = await redis.hmget(key, fields)
        # 排除不存在的字段
        result = {
            field: _try_json_decode(value)
            for field, value in zip(fields, values)
            if value is not None
        }
    else:
        raw = await redis.hgetall(key)
        result = {k: _try_json_decode(v) for k, v in raw.items()}

    # 空值缓存哨兵：只有 __null__ 字段 → 返回 {"__null__": True}
    # 调用方可以判断 `cache == {"__null__": True}` 或 `cache.get("__null__")`
    # 其他情况 → 返回 None
    if not result:
        return None
    if list(result.keys()) == ["__null__"]:
        return {"__null__": True}
    return result


async def get_hash_field(
    redis: Redis,
    key: str,
    field: str,
) -> Any | None:
    """从 Hash 中获取单个字段值。

    Args:
        redis: Redis 异步客户端。
        key: Redis key。
        field: 字段名。

    Example:
        >>> name = await get_hash_field(redis, "user:1001", "name")
    """
    value = await redis.hget(key, field)
    if value is None:
        return None
    return _try_json_decode(value)


async def delete_hash_object(redis: Redis, key: str) -> bool:
    """删除 Hash 对象。

    Returns:
        True 表示 key 存在且已删除，False 表示 key 不存在。
    """
    deleted = await redis.delete(key)
    if deleted:
        logger.info("hash 对象已删除: key=%s", key)
        return True
    logger.warning("hash 对象删除失败，key 不存在: key=%s", key)
    return False


def _try_json_decode(value: str | bytes) -> Any:
    """尝试 JSON 反序列化，失败则原样返回字符串。"""
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError, ValueError):
        return value
