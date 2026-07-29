from pydantic import ConfigDict
from pydantic import Field
from sqlalchemy import BigInteger, String, Integer
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime

from .table_base import TableBase, TableModel


class ShopType(TableBase):
    """店铺类型表。"""

    __tablename__ = "tb_shop_type"

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True, comment="主键"
    )
    name: Mapped[str | None] = mapped_column(
        String(32), nullable=True, comment="类型名称"
    )
    icon: Mapped[str | None] = mapped_column(
        String(255), nullable=True, comment="图标"
    )
    sort: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="顺序"
    )


class ShopTypeModel(TableModel):
    """店铺类型接口返回模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="主键")
    name: str | None = Field(description="类型名称")
    icon: str | None = Field(description="图标")
    sort: int | None = Field(description="顺序")
    create_time: datetime = Field(description="创建时间")
    update_time: datetime = Field(exclude=False, description="更新时间")
    is_deleted: bool = Field(default=False, exclude=False, description="是否删除")
