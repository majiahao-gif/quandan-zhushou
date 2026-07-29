from app.core.logger import logger
from app.models.mysql_model.voucher import Voucher, VoucherModel
from app.service.mysql_service.voucher import voucher_service
from app.util.response import Result


class VoucherController:
    """代金券控制器。"""

    @staticmethod
    async def queryVoucherOfShop(shop_id: int):
        """查询指定店铺的优惠券列表。
        """
        logger.info("查询店铺优惠券列表: shop_id=%s", shop_id)

        rows, _ = await voucher_service.get_model_by_info(shop_id=shop_id)
        logger.info("优惠券查询完成,共 %s 条", len(rows))

        if not rows:
            return Result.success(msg="查询成功", data=[])

        data = [VoucherModel.model_validate(row).model_dump(mode="json") for row in rows]
        return Result.success(msg="查询成功", data=data)