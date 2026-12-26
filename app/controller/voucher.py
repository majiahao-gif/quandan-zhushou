from datetime import UTC

from sqlalchemy import select

from app.db import get_session
from app.models.mysql_model import Voucher, VoucherModel
from app.models.mysql_model.flash import Sale
from app.util.response import Result


class VoucherController:
    @staticmethod
    async def queryVoucherOfShop(shop_id: int):
        async with get_session() as db:
            rows = await db.execute(
                select(Voucher, Sale)
                .outerjoin(Sale)
                .where(
                    Voucher.shop_id == shop_id, Voucher.is_deleted.is_(False), Voucher.status == 1
                )
                .order_by(Voucher.id)
            )
            data = []
            for voucher, sale in rows:
                item = VoucherModel.model_validate(voucher).model_dump(mode="json")
                if sale:
                    item.update(
                        stock=sale.stock,
                        beginTime=sale.starts_at.replace(tzinfo=UTC),
                        endTime=sale.ends_at.replace(tzinfo=UTC),
                    )
                data.append(item)
        return Result.success(data=data)
