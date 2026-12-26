from app.models.mysql_model.voucher import Voucher, VoucherModel
from app.service.mysql_service.db_service_base import DBServiceBase


class VoucherDBService(DBServiceBase):
    """代金券数据库服务。"""

    pass


voucher_service = VoucherDBService(Voucher, VoucherModel)
