import uuid as uuid_pkg
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Boolean, DateTime, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TableModel(BaseModel):
    """MySQL 数据库模型接口返回公共字段。"""

    model_config = ConfigDict(from_attributes=True)

    uuid: str = Field(description="UUID")
    create_time: datetime = Field(description="创建时间")
    update_time: datetime = Field(exclude=True, description="更新时间")
    is_deleted: bool = Field(default=False, exclude=True, description="是否删除")


class TableBase(Base):
    """MySQL 数据库模型公共基类。"""

    __abstract__ = True

    uuid: Mapped[str] = mapped_column(
        String(36),
        default=lambda: str(uuid_pkg.uuid4()),
        comment="UUID",
    )

    create_time: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        comment="创建时间",
    )

    update_time: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
        comment="更新时间",
    )

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
        index=True,
        comment="是否删除",
    )
