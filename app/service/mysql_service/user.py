from app.models.mysql_model.user import User, UserModel
from app.service.mysql_service.db_service_base import DBServiceBase


class UserDBService(DBServiceBase):
    """用户数据库服务。"""

    pass


user_service = UserDBService(User, UserModel)
