import json
from uuid import uuid4

from sqlalchemy import select

from app.core.logger import logger
from app.core.redis_const import CACHE_NULL_SHOP_CACHE_TTL, calc_shop_ttl
from app.db import get_session
from app.models.mysql_model import Shop, ShopModel
from app.service.redis_service.cache import ensure_index, invalidate


def serialize(shop):
    return ShopModel.model_validate(shop).model_dump(mode="json")


async def cached(redis, key, load, background=None):
    """Details have a soft deadline and a bounded stale window. Lists use plain TTL."""
    ready = key + ":ready"

    async def build():
        data = await load()
        ttl = calc_shop_ttl() if data else CACHE_NULL_SHOP_CACHE_TTL
        raw = json.dumps(data, ensure_ascii=False)

        def publish(pipe):
            pipe.set(key, raw, ex=ttl)
            if background is not None:
                pipe.set(ready, 1, ex=ttl - 300 if data else ttl)

        return publish

    async def refresh():
        try:
            await ensure_index(redis, key, build, exists=ready, wait=False)
        except Exception:  # noqa: BLE001 - stale content has already been returned
            logger.exception("店铺缓存后台重建失败 %s", key)

    for _ in range(2):
        if background is None:
            raw, fresh = await redis.get(key), True
        else:
            raw, fresh = await redis.mget(key, ready)
        if raw is not None:
            if not fresh and raw != "null":
                background.add_task(refresh)
            return json.loads(raw)
        await ensure_index(redis, key, build)
    return await load()


def detail_key(shop_id):
    return f"shop:v2:{shop_id}"


def geo_key(type_id):
    return f"geo:shops:{type_id}"


async def invalidate_shop(redis, shop_id, types):
    async with redis.pipeline() as pipe:
        invalidate(pipe, detail_key(shop_id))
        for type_id in types:
            invalidate(pipe, geo_key(type_id))
            # Old pages expire by TTL; new readers never need SCAN / KEYS.
            pipe.set(f"shops:version:{type_id}", uuid4().hex)
        await pipe.execute()


async def nearby(redis, type_id, x, y, start, size):
    key = geo_key(type_id)

    async def build():
        async with get_session() as db:
            rows = (
                await db.execute(
                    select(Shop.x, Shop.y, Shop.id).where(
                        Shop.type_id == type_id,
                        Shop.is_deleted.is_(False),
                        Shop.x.between(0, 180),
                        Shop.y.between(0, 85.05112878),
                    )
                )
            ).all()

        def publish(pipe):
            pipe.delete(key)
            for i in range(0, len(rows), 500):
                pipe.geoadd(
                    key,
                    [
                        v
                        for lon, lat, sid in rows[i : i + 500]
                        for v in (float(lon), float(lat), str(sid))
                    ],
                )
            ttl = calc_shop_ttl() if rows else CACHE_NULL_SHOP_CACHE_TTL
            pipe.expire(key, ttl + 5)
            pipe.set(key + ":ready", 1, ex=ttl)

        return publish

    await ensure_index(redis, key, build, exists=key + ":ready")
    hits = await redis.geosearch(
        key,
        longitude=x,
        latitude=y,
        radius=5000,
        unit="m",
        sort="ASC",
        count=start + size,
        withdist=True,
    )
    distances = {int(sid): float(distance) for sid, distance in hits[start:]}
    if not distances:
        return []
    async with get_session() as db:
        shops = await db.scalars(
            select(Shop).where(
                Shop.id.in_(distances), Shop.type_id == type_id, Shop.is_deleted.is_(False)
            )
        )
        by_id = {shop.id: serialize(shop) for shop in shops}
    return [dict(by_id[sid], distance=meters) for sid, meters in distances.items() if sid in by_id]
