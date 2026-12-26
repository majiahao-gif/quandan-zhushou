"""MySQL is authoritative. Redis only remembers committed, immutable order IDs."""

import asyncio
import hashlib
import hmac
import os
import time
from uuid import uuid4

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.init_db import engine
from app.service import offer_policy
from app.models.mysql_model.claim import Claim, Campaign  # register both for create_all

BASELINE = os.getenv("CLAIM_BASELINE") == "1"
# Bounded stripe count avoids unbounded per-key state. MySQL remains the final arbiter.
LANES = [asyncio.Semaphore(8) for _ in range(256)]
SECRET = os.getenv("VOUCHER_SECRET", "").encode()
AVAILABLE = """v.status=1 AND v.type=1 AND v.is_deleted=0 AND v.pay_value=0
    AND c.starts_at<=UTC_TIMESTAMP() AND c.ends_at>UTC_TIMESTAMP()"""
SOURCE = "tb_claim_campaign c JOIN tb_voucher v ON v.id=c.voucher_id"
LOOKUP = text("SELECT id FROM tb_claim_order WHERE user_id=:uid AND voucher_id=:vid")
INSERT = text(
    """INSERT INTO tb_claim_order (id,user_id,voucher_id,created_at)
              VALUES (:oid,:uid,:vid,UTC_TIMESTAMP())"""
)
DEBIT = text(
    f"""UPDATE {SOURCE} SET c.stock=c.stock-1
    WHERE c.voucher_id=:vid AND c.stock>0 AND v.actual_value=:value AND v.shop_id=:shop
    AND {AVAILABLE}"""
)


def sign(uid, payload):
    if len(SECRET) < 32:
        raise HTTPException(503, "请先配置 VOUCHER_SECRET")
    return hmac.digest(SECRET, f"claim-v1:{uid}:{payload}".encode(), hashlib.sha256).hex()


async def preview(uid, vid):
    async with engine.connect() as db:
        row = (
            (
                await db.execute(
                    text(
                        f"""SELECT v.id,v.shop_id,v.title,v.pay_value,
            v.actual_value,c.stock,c.ends_at FROM {SOURCE}
            WHERE c.voucher_id=:vid AND c.stock>0 AND v.shop_id IS NOT NULL AND {AVAILABLE}"""
                    ),
                    {"vid": vid},
                )
            )
            .mappings()
            .first()
        )
        if not row:
            raise HTTPException(409, "活动不可用或已售罄")
        stamp, data = await offer_policy.binding(db, vid)
    payload = f"{vid}.{row.shop_id}.{row.actual_value}.{int(time.time())+120}.{stamp}"
    return {
        "action": "preview",
        "voucher": dict(row),
        "version": data["version"],
        "quote": data,
        "ticket": payload + "." + sign(uid, payload),
    }


def verify(uid, ticket):
    payload, _, mac = ticket.rpartition(".")
    if not mac.isascii() or not hmac.compare_digest(sign(uid, payload), mac):
        raise HTTPException(403, "预览凭证无效")
    parts = payload.split(".")
    if len(parts) not in (4, 5):
        raise HTTPException(403, "凭证格式错误")
    vid, shop, value, deadline = map(int, parts[:4])
    if time.time() >= deadline:
        raise HTTPException(410, "请重新预览")
    return dict(
        uid=uid,
        vid=vid,
        shop=shop,
        value=value,
        oid=uuid4().hex,
        deadline=deadline,
        stamp=parts[4] if len(parts) == 5 else None,
    )


async def write(params):
    # Both paths share the confirmation checks, uniqueness constraint and commit boundary.
    try:
        async with engine.begin() as db:
            if BASELINE:
                await db.execute(
                    text(
                        """SELECT stock FROM tb_claim_campaign
                    WHERE voucher_id=:vid FOR UPDATE"""
                    ),
                    params,
                )
                existing = await db.scalar(LOOKUP, params)
                if existing:
                    return existing, False
            snap = await offer_policy.check_quote(db, params)
            changed = (await db.execute(DEBIT, params)).rowcount
            if not changed:
                existing = await db.scalar(LOOKUP, params)
                if existing:
                    return existing, False
                raise HTTPException(409, "库存不足或活动已变更")
            await db.execute(INSERT, params)
            await offer_policy.snapshot(db, params["oid"], snap)
        return params["oid"], True
    except IntegrityError as exc:
        # A concurrent winner may already own this voucher. Roll back the debit first.
        if exc.orig.args[0] != 1062:
            raise
        async with engine.connect() as db:
            existing = await db.scalar(LOOKUP, params)
        if not existing:
            raise
        return existing, False


async def confirm(uid, ticket, redis):
    params = verify(uid, ticket)
    if BASELINE:
        return await _confirm(params, redis)
    # Queue before allocating a connection. Re-read cache after queueing, so late
    # retries can reuse the winner and later requests can observe the empty hint.
    lane = LANES[params["vid"] % len(LANES)]
    try:
        await asyncio.wait_for(lane.acquire(), timeout=5)
    except TimeoutError:
        raise HTTPException(503, "排队超时，请稍后重试")
    try:
        return await _confirm(verify(uid, ticket), redis)
    finally:
        lane.release()


async def _confirm(params, redis):
    uid = params["uid"]
    vid = params["vid"]
    key = f"claim:v1:{vid}:{uid}"
    empty = f"claim:empty:{vid}"
    if not BASELINE:
        try:
            oid, depleted = await redis.mget(key, empty)
        except RedisError:
            oid = depleted = None
        if oid:
            return {"order": oid, "created": False}
        if depleted:
            # Only a hint. Check MySQL without an exclusive lock: a winner may have
            # lost its cache entry, or the campaign may have been restocked.
            async with engine.connect() as db:
                row = (
                    await db.execute(
                        text(
                            """SELECT c.stock,o.id FROM tb_claim_campaign c
                    LEFT JOIN tb_claim_order o ON o.voucher_id=c.voucher_id AND o.user_id=:uid
                    WHERE c.voucher_id=:vid"""
                        ),
                        params,
                    )
                ).first()
            if row and row.id:
                return {"order": row.id, "created": False}
            if row and row.stock == 0:
                raise HTTPException(409, "库存不足或活动已变更")
    try:
        oid, created = await write(params)
    except HTTPException as exc:
        if not BASELINE and exc.status_code == 409:
            try:
                await redis.set(empty, "1", ex=10, nx=True)
            except RedisError:
                pass
        raise
    if not BASELINE:
        try:
            await redis.set(key, oid, ex=180)
        except RedisError:
            pass
    return {"order": oid, "created": created}
