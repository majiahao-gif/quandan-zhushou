"""博客表 ORM 模型。

字段已经与真实数据库对齐（参考 hmdp.sql 备份）：
- 主键、user_id、liked、comments 都是 UNSIGNED
- liked 默认 0、comments 默认 NULL
- 数据库默认不包含 is_deleted、uuid（TableBase 自动添加,会被 auto_migrate 补上）
"""

from pydantic import ConfigDict
from pydantic import Field
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import BigInteger, String, Integer
from sqlalchemy.dialects.mysql import BIGINT
from datetime import datetime

from .table_base import TableBase, TableModel


class Blog(TableBase):
    """博客表。"""

    __tablename__ = "tb_blog"

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
        comment="主键",
    )
    shop_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False, comment="店铺ID"
    )
    user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), nullable=False, comment="用户ID"
    )
    title: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="标题"
    )
    images: Mapped[str] = mapped_column(
        String(2048), nullable=False, comment='探店的照片,最多9张,多张以","隔开'
    )
    content: Mapped[str] = mapped_column(
        String(2048), nullable=False, comment="探店的文字描述"
    )
    liked: Mapped[int] = mapped_column(
        Integer, nullable=True, default=0, comment="点赞数"
    )
    comments: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None, comment="评论数"
    )


class BlogModel(TableModel):
    """博客接口返回模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="主键")
    shop_id: int = Field(description="店铺ID")
    user_id: int = Field(description="用户ID")
    title: str = Field(description="标题")
    images: str = Field(description='探店的照片,最多9张,多张以","隔开')
    content: str = Field(description="探店的文字描述")
    liked: int | None = Field(default=None, description="点赞数")
    comments: int | None = Field(default=None, description="评论数")
    create_time: datetime = Field(description="创建时间")
    update_time: datetime = Field(exclude=True, description="更新时间")
    is_deleted: bool = Field(default=False, exclude=True, description="是否删除")
