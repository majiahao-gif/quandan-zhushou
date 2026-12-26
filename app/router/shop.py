from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request
from redis.asyncio import Redis

from app.controller import shop
from app.core.access import require_admin
from app.db.init_redis import get_redis
from app.models.mysql_model.shop import ShopCreate, ShopUpdateReq
from app.service.activity import today, visit
from app.util.response import Result

router = APIRouter(tags=["店铺"])
admin = [Depends(require_admin)]


@router.post("", dependencies=admin)
async def create(body: ShopCreate, redis: Redis = Depends(get_redis)):
    return Result.success(data=await shop.save_shop(body, redis))


@router.put("", dependencies=admin)
async def update(body: ShopUpdateReq, redis: Redis = Depends(get_redis)):
    return Result.success(data=await shop.save_shop(body, redis, body.id))


@router.get("/of/type")
async def list_type(
    type_id: int = Query(gt=0, alias="typeId"),
    current: int = Query(1, ge=1, le=10000),
    x: float | None = Query(None, ge=-180, le=180),
    y: float | None = Query(None, ge=-85.05112878, le=85.05112878),
    redis: Redis = Depends(get_redis),
):
    return Result.success(data=await shop.by_type(redis, type_id, current, x, y))


@router.get("/of/name")
async def search(name: str = Query("", max_length=128), current: int = Query(1, ge=1)):
    return Result.success(data=await shop.by_name(name, current))


@router.get("/{shop_id}/uv", dependencies=admin)
async def uv(
    shop_id: int = Path(gt=0), days: int = Query(1, ge=1, le=31), redis: Redis = Depends(get_redis)
):
    day = today()
    keys = [f"uv:shop:{shop_id}:{day - timedelta(days=i)}" for i in range(days)]
    return Result.success(data={"days": days, "uv": await redis.pfcount(*keys)})


@router.get("/{shop_id}")
async def detail(
    request: Request,
    background: BackgroundTasks,
    shop_id: int = Path(gt=0),
    redis: Redis = Depends(get_redis),
):
    data = await shop.by_id(redis, shop_id, background)
    if not data:
        return Result.error("店铺不存在")
    if user := getattr(request.state, "user", None):
        await visit(redis, shop_id, user["id"])
    return Result.success(data=data)
