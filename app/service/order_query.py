"""Owner-scoped order reads. Only committed order identities may be cached."""

from datetime import UTC, datetime

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import and_, or_, select

from app.db import get_session
from app.models.mysql_model import FlashOrder, Voucher
from app.service import flash


def created(oid, vid):
    return {"order": oid, "status": "created", "voucherId": int(vid)}


async def from_db(uid, oid):
    async with get_session() as db:
        return await db.scalar(
            select(FlashOrder.voucher_id).where(FlashOrder.id == oid, FlashOrder.user_id == uid)
        )


async def status(redis, uid, oid):
    try:
        vid, state = await redis.mget(flash.committed_key(uid, oid), flash.status_key(oid))
    except RedisError:
        vid = state = None
        unavailable = True
    else:
        unavailable = False
    if vid and vid.isdecimal():
        return created(oid, vid)

    # The consumer can die between SQL commit and ACK. Even pending requires a DB check.
    vid = await from_db(uid, oid)
    if vid is not None:
        if not unavailable:
            try:
                await redis.set(flash.committed_key(uid, oid), vid, ex=86400)
            except RedisError:
                pass
        return created(oid, vid)
    if unavailable:
        raise HTTPException(503, "暂时无法确认排队状态")
    if not state or not state.startswith(f"{uid}:"):
        raise HTTPException(404, "订单不存在或排队记录已过期")
    return {"order": oid, "status": state.split(":", 1)[1]}


async def by_voucher(redis, uid, vid):
    oid = await redis.hget(flash.sale_key(vid), str(uid))
    if oid:
        return await status(redis, uid, oid)
    async with get_session() as db:
        oid = await db.scalar(
            select(FlashOrder.id).where(FlashOrder.user_id == uid, FlashOrder.voucher_id == vid)
        )
    if oid is None:
        raise HTTPException(404, "未找到该券的订单")
    return created(oid, vid)


async def mine(uid, limit, before):
    stmt = (
        select(FlashOrder, Voucher.title)
        .join(Voucher, Voucher.id == FlashOrder.voucher_id)
        .where(FlashOrder.user_id == uid)
    )
    if before:
        try:
            stamp, oid = before.split(".")
            when = datetime.fromtimestamp(int(stamp), UTC).replace(tzinfo=None)
        except (ValueError, OverflowError, OSError) as error:
            raise HTTPException(422, "无效游标") from error
        stmt = stmt.where(
            or_(
                FlashOrder.created_at < when,
                and_(FlashOrder.created_at == when, FlashOrder.id < oid),
            )
        )
    async with get_session() as db:
        rows = (
            await db.execute(
                stmt.order_by(FlashOrder.created_at.desc(), FlashOrder.id.desc()).limit(limit + 1)
            )
        ).all()
    items = [
        dict(
            created(order.id, order.voucher_id),
            title=title,
            createdAt=order.created_at.replace(tzinfo=UTC),
        )
        for order, title in rows[:limit]
    ]
    cursor = None
    if len(rows) > limit:
        last = items[-1]
        cursor = f"{int(last['createdAt'].timestamp())}.{last['order']}"
    return {"items": items, "next": cursor}
