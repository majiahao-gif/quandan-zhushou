from app.models.mysql_model.shop import Shop, ShopModel
from app.service.mysql_service.db_service_base import DBServiceBase


class ShopDBService(DBServiceBase):
    """店铺数据库服务。"""

    pass


shop_service = ShopDBService(Shop, ShopModel)
