from fastapi import HTTPException
from sqlalchemy import select

from app.core.mysql_const import DEFAULT_PAGE_SIZE
from app.db import get_session
from app.models.mysql_model import Shop
from app.service.redis_service.shop_cache import (
    cached,
    detail_key,
    invalidate_shop,
    nearby,
    serialize,
)


async def save_shop(body, redis, shop_id=None):
    fields = body.model_dump(exclude_none=True, exclude={"id"})
    if not fields:
        raise HTTPException(422, "缺少更新字段")
    async with get_session() as db:
        if shop_id is None:
            shop = Shop(**fields)
            db.add(shop)
            await db.flush()
            types = {shop.type_id}
        else:
            shop = await db.get(Shop, shop_id, with_for_update=True)
            if not shop or shop.is_deleted:
                raise HTTPException(404, "店铺不存在")
            types = {shop.type_id}
            for field, value in fields.items():
                setattr(shop, field, value)
            types.add(shop.type_id)
    await invalidate_shop(redis, shop.id, types)
    return shop.id


async def by_type(redis, type_id, current, x, y):
    start = (current - 1) * DEFAULT_PAGE_SIZE
    if (x is None) != (y is None):
        raise HTTPException(422, "请同时提供经度 x 和纬度 y")
    if x is not None:
        return await nearby(redis, type_id, x, y, start, DEFAULT_PAGE_SIZE)

    async def load():
        async with get_session() as db:
            rows = await db.scalars(
                select(Shop)
                .where(Shop.type_id == type_id, Shop.is_deleted.is_(False))
                .order_by(Shop.id)
                .offset(start)
                .limit(DEFAULT_PAGE_SIZE)
            )
            return [serialize(row) for row in rows]

    version = await redis.get(f"shops:version:{type_id}") or "0"
    return await cached(redis, f"shops:page:{type_id}:{version}:{current}", load)


async def by_id(redis, shop_id, background):
    async def load():
        async with get_session() as db:
            shop = await db.get(Shop, shop_id)
            return serialize(shop) if shop and not shop.is_deleted else None

    return await cached(redis, detail_key(shop_id), load, background)


async def by_name(name, current):
    async with get_session() as db:
        rows = await db.scalars(
            select(Shop)
            .where(Shop.is_deleted.is_(False), Shop.name.contains(name, autoescape=True))
            .order_by(Shop.id)
            .offset((current - 1) * DEFAULT_PAGE_SIZE)
            .limit(DEFAULT_PAGE_SIZE)
        )
        return [serialize(row) for row in rows]
