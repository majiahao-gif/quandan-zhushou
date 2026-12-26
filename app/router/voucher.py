from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.controller.voucher import VoucherController
from app.core.access import current_id, require_admin
from app.db import get_session
from app.models.mysql_model import Shop, Voucher
from app.models.mysql_model.flash import Sale
from app.service import flash, order_query
from app.service.activity import CST
from app.util.response import Result

router = APIRouter(tags=["代金券"])
orders = APIRouter(tags=["秒杀订单"])


class NewVoucher(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_strip_whitespace=True)
    shop_id: int = Field(alias="shopId", gt=0)
    title: str = Field(min_length=1, max_length=255)
    sub_title: str | None = Field(None, alias="subTitle", max_length=255)
    rules: str | None = Field(None, max_length=1024)
    pay_value: int = Field(alias="payValue", ge=0, le=10**12)
    actual_value: int = Field(alias="actualValue", gt=0, le=10**12)


class FlashVoucher(NewVoucher):
    stock: int = Field(gt=0, le=1000000)
    begin_time: datetime = Field(alias="beginTime")
    end_time: datetime = Field(alias="endTime")


def utc(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=CST)
    return value.astimezone(UTC).replace(tzinfo=None, microsecond=0)


async def save(body):
    sale = isinstance(body, FlashVoucher)
    fields = body.model_dump(include=set(NewVoucher.model_fields))
    async with get_session() as db:
        shop = await db.get(Shop, body.shop_id)
        if not shop or shop.is_deleted:
            raise HTTPException(404, "店铺不存在")
        voucher = Voucher(**fields, type=int(sale), status=1)
        db.add(voucher)
        await db.flush()
        if sale:
            start, end = utc(body.begin_time), utc(body.end_time)
            if start >= end or end <= datetime.now(UTC).replace(tzinfo=None):
                raise HTTPException(422, "活动时间无效")
            db.add(Sale(voucher_id=voucher.id, stock=body.stock, starts_at=start, ends_at=end))
    return voucher.id


@router.post("", dependencies=[Depends(require_admin)])
async def create(body: NewVoucher):
    return Result.success(data=await save(body))


@router.post("/seckill", dependencies=[Depends(require_admin)])
async def publish(body: FlashVoucher, request: Request):
    vid = await save(body)
    await flash.warm(request.state.redis, vid)
    return Result.success(data=vid)


@router.get("/list/{shop_id}")
async def queryVoucherOfShop(shop_id: int = Path(gt=0)):
    return await VoucherController.queryVoucherOfShop(shop_id)


@orders.post("/seckill/{vid}", status_code=202)
async def seckill(request: Request, vid: int = Path(gt=0)):
    oid = await flash.reserve(request.state.redis, current_id(request), vid)
    return {"code": 0, "success": True, "msg": "已受理，请查询订单状态", "data": oid}


@orders.get("/mine")
async def my_orders(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    before: str | None = Query(None, pattern=r"^[0-9]{1,11}\.[0-9a-f]{32}$"),
):
    """按受理时间倒序查询已落库的秒杀订单，下一页传返回的 next。"""
    return Result.success(data=await order_query.mine(current_id(request), limit, before))


@orders.get("/by-voucher/{vid}")
async def find_order(request: Request, vid: int = Path(gt=0)):
    """关闭页面后，按券号找回本人订单或受理结果。"""
    return Result.success(
        data=await order_query.by_voucher(request.state.redis, current_id(request), vid)
    )


@orders.get("/{oid}")
async def order(request: Request, oid: str = Path(pattern="^[0-9a-f]{32}$")):
    return Result.success(
        data=await order_query.status(request.state.redis, current_id(request), oid)
    )


@orders.get("/ops/queue", dependencies=[Depends(require_admin)])
async def queue(request: Request):
    redis = request.state.redis
    pending = await redis.xpending(flash.STREAM, flash.GROUP)
    entries = await redis.xrange(flash.DEAD, count=20)
    return Result.success(
        data={
            "outstanding": await redis.xlen(flash.STREAM),
            "pending": pending["pending"],
            "dead": await redis.xlen(flash.DEAD),
            "deadIds": [mid for mid, _ in entries],
        }
    )


@orders.post("/ops/retry/{mid}", dependencies=[Depends(require_admin)])
async def retry(request: Request, mid: str = Path(pattern=r"^[0-9]+-[0-9]+$")):
    return Result.success(data=await flash.redrive(request.state.redis, mid))
