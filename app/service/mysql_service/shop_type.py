from app.models.mysql_model import ShopType, ShopTypeModel
from app.service.mysql_service.db_service_base import DBServiceBase


class ShopTypeDBService(DBServiceBase):
    """店铺类型数据库服务。"""

    pass


shop_type_service = ShopTypeDBService(ShopType, ShopTypeModel)
