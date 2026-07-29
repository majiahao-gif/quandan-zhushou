from fastapi import APIRouter, Path

from app.controller.voucher import VoucherController

router = APIRouter(tags=["代金券"])


@router.get("/list/{shop_id}")
async def queryVoucherOfShop(
    shop_id: int = Path(..., description="商铺ID"),
):
    """查询指定店铺的优惠券列表。
    :param shop_id: 商铺ID
    """
    return await VoucherController.queryVoucherOfShop(shop_id)