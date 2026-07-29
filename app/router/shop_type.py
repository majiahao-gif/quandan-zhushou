from fastapi import APIRouter,Depends
from app.models.mysql_model import ShopType, ShopTypeModel
from app.core.logger import logger
from app.controller.shop_type import ShopTypeController
from redis.asyncio import Redis
from app.db.init_redis import get_redis

router = APIRouter(tags=["店铺类型"])

@router.get("/list")
async def queryTypeList(redis:Redis = Depends(get_redis)):
    result = await ShopTypeController.queryTypeList(redis)
    return result
   