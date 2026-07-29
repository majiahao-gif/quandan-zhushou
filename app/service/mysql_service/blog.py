from app.models.mysql_model.blog import Blog, BlogModel
from app.service.mysql_service.db_service_base import DBServiceBase


class BlogDBService(DBServiceBase):
    """博客数据库服务。"""

    pass


blog_service = BlogDBService(Blog, BlogModel)
