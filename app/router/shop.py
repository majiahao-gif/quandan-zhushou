from fastapi import APIRouter, Depends, Path, Query
from app.db.init_redis import get_redis
from app.controller.shop import ShopController
from redis.asyncio import Redis
from app.models.mysql_model.shop import ShopUpdateReq


router = APIRouter(tags=["店铺"])

@router.put("")
async def updateShop(shop: ShopUpdateReq, redis: Redis = Depends(get_redis)):
    """更新店铺信息。
    :param shop: 店铺信息
    """
    return await ShopController.updateShop(shop, redis) 

@router.get("/of/type")
async def queryShopByType(
    type_id: int = Query(..., alias="typeId", description="店铺类型ID"),
    current: int = Query(1, description="当前页码，从1开始"),
    redis: Redis = Depends(get_redis),
):
    """根据店铺类型分页查询店铺列表。
    :param type_id: 店铺类型ID
    :param current: 当前页码，从1开始，默认1
    """
    return await ShopController.queryShopByType(type_id, current, redis)


@router.get("/{shop_id}")
async def queryShopById(
    shop_id: int = Path(..., description="商铺ID"),
    redis: Redis = Depends(get_redis),
):
    """根据商铺 ID 查询详情。
    :param shop_id: 商铺ID
    """
    return await ShopController.queryShopById(shop_id, redis)
