from pydantic import ConfigDict, Field
from sqlalchemy import String
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

from .table_base import TableBase, TableModel


class User(TableBase):
    """用户表。"""

    __tablename__ = "tb_user"

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
        comment="主键",
    )
    phone: Mapped[str] = mapped_column(
        String(11),
        nullable=False,
        unique=True,
        comment="手机号码",
    )
    password: Mapped[str] = mapped_column(
        String(128),
        nullable=True,
        server_default="",
        comment="密码，加密存储",
    )
    nick_name: Mapped[str] = mapped_column(
        String(32),
        nullable=True,
        server_default="",
        comment="昵称，默认是用户id",
    )
    icon: Mapped[str] = mapped_column(
        String(255),
        nullable=True,
        server_default="",
        comment="人物头像",
    )


class UserModel(TableModel):
    """用户接口返回模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="主键")
    uuid: str = Field(description="用户唯一标识")
    phone: str = Field(description="手机号码")
    nick_name: str = Field(description="昵称")
    icon: str = Field(description="人物头像")


class UserInfo(Base):
    """Public profile fields compatible with the original tb_user_info."""

    __tablename__ = "tb_user_info"

    user_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=False
    )
    city: Mapped[str | None] = mapped_column(String(64))
    introduce: Mapped[str | None] = mapped_column(String(128))
    level: Mapped[int | None] = mapped_column(default=0)
