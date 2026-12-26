"""Redis admission and durable, idempotent order creation. All times are UTC."""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from redis.exceptions import RedisError, ResponseError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.logger import logger
from app.db import engine, get_session
from app.models.mysql_model import Voucher
from app.models.mysql_model.flash import FlashOrder, Sale
from app.service.redis_service.cache import ensure_index

STREAM = "flash:orders"
DEAD = "flash:dead"
GROUP = "persist"
IDLE_MS = 30000
MAX_FAILURES = 5


def sale_key(vid):
    return f"flash:sale:{vid}"


def committed_key(uid, oid):
    return f"flash:committed:{uid}:{oid}"


def status_key(oid):
    return f"flash:result:{oid}"


def epoch(dt):
    return int(dt.replace(tzinfo=UTC).timestamp())


async def warm(redis, vid):
    """Never overwrite live reservations. Reconstruct committed buyers on a cold start."""

    async def build():
        async with get_session() as db:
            sale = await db.scalar(
                select(Sale)
                .join(Voucher)
                .where(Sale.voucher_id == vid, Voucher.status == 1, Voucher.is_deleted.is_(False))
            )
            if not sale or epoch(sale.ends_at) <= datetime.now(UTC).timestamp():
                raise HTTPException(409, "秒杀未发布或已结束")
            buyers = await db.execute(
                select(FlashOrder.user_id, FlashOrder.id).where(FlashOrder.voucher_id == vid)
            )
            state = {
                "stock": sale.stock,
                "start": epoch(sale.starts_at),
                "end": epoch(sale.ends_at),
            }
            state.update({str(uid): oid for uid, oid in buyers})

        def publish(pipe):
            pipe.hset(sale_key(vid), mapping=state)
            pipe.expireat(sale_key(vid), state["end"] + 86400)

        return publish

    await ensure_index(redis, sale_key(vid), build)


async def preload(redis):
    async with get_session() as db:
        ids = (
            await db.scalars(
                select(Sale.voucher_id)
                .join(Voucher)
                .where(
                    Sale.ends_at > datetime.now(UTC).replace(tzinfo=None),
                    Voucher.status == 1,
                    Voucher.is_deleted.is_(False),
                )
            )
        ).all()
    for vid in ids:
        try:
            await warm(redis, vid)
        except HTTPException as exc:
            logger.warning("跳过活动预热 %s %s", vid, exc.detail)


# No second broker hand-off. Queue and reserve inside a single Redis script.
_ADMIT = """
local prior = redis.call('hget',KEYS[1],ARGV[1])
if prior then return prior end
local now = tonumber(redis.call('time')[1])
local sale = redis.call('hmget',KEYS[1],'start','end','stock')
if not sale[1] then return 'cold' end
if now < tonumber(sale[1]) then return 'early' end
if now >= tonumber(sale[2]) then return 'late' end
if tonumber(sale[3]) <= 0 then return 'empty' end
redis.call('xadd',KEYS[2],'*','uid',ARGV[1],'vid',ARGV[2],'oid',ARGV[3],'ts',now)
redis.call('hincrby',KEYS[1],'stock',-1)
redis.call('hset',KEYS[1],ARGV[1],ARGV[3])
redis.call('set',KEYS[3],ARGV[1]..':pending','EX',86400)
return ARGV[3]
"""


async def reserve(redis, uid, vid):
    oid = uuid4().hex
    for _ in range(2):
        result = await redis.eval(_ADMIT, 3, sale_key(vid), STREAM, status_key(oid), uid, vid, oid)
        if result == "cold":
            await warm(redis, vid)
            continue
        errors = {"early": "秒杀尚未开始", "late": "秒杀已结束", "empty": "库存不足"}
        if result in errors:
            raise HTTPException(409, errors[result])
        return result
    raise HTTPException(503, "活动初始化中，请重试")


async def persist(msg):
    """The sale row lock serializes retries, even after losing Redis state."""
    p = {
        "uid": int(msg["uid"]),
        "vid": int(msg["vid"]),
        "oid": msg["oid"],
        "accepted": datetime.fromtimestamp(int(msg["ts"]), UTC).replace(tzinfo=None),
    }
    async with engine.begin() as db:
        await db.execute(
            text("SELECT stock FROM tb_flash_sale WHERE voucher_id=:vid FOR UPDATE"), p
        )
        existing = await db.scalar(
            text("""
            SELECT id FROM tb_flash_order WHERE voucher_id=:vid AND user_id=:uid FOR UPDATE
        """),
            p,
        )
        if existing:
            return existing
        changed = await db.execute(
            text("""
            UPDATE tb_flash_sale s JOIN tb_voucher v ON v.id=s.voucher_id
            SET s.stock=s.stock-1 WHERE s.voucher_id=:vid AND s.stock>0
              AND s.starts_at<=:accepted AND s.ends_at>:accepted
              AND v.status=1 AND v.type=1 AND v.is_deleted=0
              AND NOT EXISTS (SELECT 1 FROM tb_claim_campaign c WHERE c.voucher_id=s.voucher_id)
              AND NOT EXISTS (SELECT 1 FROM tb_offer_version p WHERE p.voucher_id=s.voucher_id)
        """),
            p,
        )
        if not changed.rowcount:
            return None
        await db.execute(
            text("""
            INSERT INTO tb_flash_order(id,voucher_id,user_id,created_at)
            VALUES(:oid,:vid,:uid,:accepted)
        """),
            p,
        )
    return p["oid"]


# Compensate only this reservation, once. A replay may refer to a different
# order after cache loss. Restore the original ID in that case.
_FINISH = """
local state='created'
if ARGV[5] == ARGV[4] then
    redis.call('set',KEYS[4],ARGV[6],'EX',86400)
end
if ARGV[5] ~= ARGV[4] then
    state='rejected'
    if redis.call('hget',KEYS[1],ARGV[3]) == ARGV[4] then
        redis.call('hincrby',KEYS[1],'stock',1)
        if ARGV[5] == '' then
            redis.call('hdel',KEYS[1],ARGV[3])
        else
            redis.call('hset',KEYS[1],ARGV[3],ARGV[5])
        end
    end
end
redis.call('set',KEYS[2],ARGV[3]..':'..state,'EX',86400)
redis.call('xack',KEYS[3],ARGV[1],ARGV[2])
redis.call('xdel',KEYS[3],ARGV[2])
"""


async def process(redis, mid, msg):
    try:
        saved = await persist(msg)
    except (SQLAlchemyError, ValueError, KeyError, OverflowError, OSError):
        logger.exception("秒杀落库异常，消息 %s 暂留 pending", mid)
        pending = await redis.xpending_range(STREAM, GROUP, mid, mid, 1)
        if pending and pending[0]["times_delivered"] >= MAX_FAILURES:
            # Commit outcome may be unknown. Do not blindly put stock back.
            async with redis.pipeline() as pipe:
                pipe.xadd(DEAD, {**msg, "source": mid})
                if "uid" in msg and "oid" in msg:
                    pipe.set(status_key(msg["oid"]), f"{msg['uid']}:review", ex=86400)
                pipe.xack(STREAM, GROUP, mid).xdel(STREAM, mid)
                await pipe.execute()
        return
    await redis.eval(
        _FINISH,
        4,
        sale_key(msg["vid"]),
        status_key(msg["oid"]),
        STREAM,
        committed_key(msg["uid"], msg["oid"]),
        GROUP,
        mid,
        msg["uid"],
        msg["oid"],
        saved or "",
        msg["vid"],
    )


async def create_group(redis):
    try:
        await redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def consume(redis):
    consumer = uuid4().hex
    cursor = "0-0"
    while True:
        try:
            cursor, abandoned, *_ = await redis.xautoclaim(
                STREAM, GROUP, consumer, IDLE_MS, cursor, count=32
            )
            for mid, msg in abandoned:
                await process(redis, mid, msg)
            streams = await redis.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=32, block=1000)
            for _, batch in streams:
                for mid, msg in batch:
                    await process(redis, mid, msg)
        except Exception:  # noqa: BLE001 - keep supervisor alive on unexpected message errors
            logger.exception("秒杀消费者异常，稍后重试")
            await asyncio.sleep(1)
            try:
                await create_group(redis)
            except RedisError:
                logger.warning("等待 Redis 恢复")


_REDRIVE = """
local entry = redis.call('xrange',KEYS[1],ARGV[1],ARGV[1])
if #entry == 0 then return false end
local fields = entry[1][2]
local msg = {}
for i=1,#fields,2 do msg[fields[i]]=fields[i+1] end
if not (msg.uid and msg.vid and msg.oid and msg.ts) then return false end
local mid = redis.call('xadd',KEYS[2],'*','uid',msg.uid,'vid',msg.vid,'oid',msg.oid,'ts',msg.ts)
redis.call('set','flash:result:'..msg.oid,msg.uid..':pending','EX',86400)
redis.call('xdel',KEYS[1],ARGV[1])
return mid
"""


async def redrive(redis, mid):
    result = await redis.eval(_REDRIVE, 2, DEAD, STREAM, mid)
    if not result:
        raise HTTPException(404, "找不到可重试的死信")
    return result
