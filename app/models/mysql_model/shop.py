from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Integer, String
from sqlalchemy.dialects.mysql import BIGINT, DOUBLE
from sqlalchemy.orm import Mapped, mapped_column

from .table_base import TableBase, TableModel


class Shop(TableBase):
    """店铺模型。

    对应 SQL（Navicat Dump）:
    - id           bigint UNSIGNED NOT NULL AUTO_INCREMENT
    - name         varchar(128) NOT NULL
    - type_id      bigint UNSIGNED NOT NULL
    - images       varchar(1024) NOT NULL
    - area         varchar(128) NULL DEFAULT NULL
    - address      varchar(255) NOT NULL
    - x            double UNSIGNED NOT NULL
    - y            double UNSIGNED NOT NULL
    - avg_price    bigint UNSIGNED NULL DEFAULT NULL
    - sold         int(10) UNSIGNED ZEROFILL NOT NULL
    - comments     int(10) UNSIGNED ZEROFILL NOT NULL
    - score        int(2) UNSIGNED ZEROFILL NOT NULL       （补全）
    - open_hours   varchar(32) NULL DEFAULT NULL             （补全）
    - create_time  timestamp NULL DEFAULT CURRENT_TIMESTAMP  （TableBase 已提供）
    - update_time  timestamp NULL DEFAULT CURRENT_TIMESTAMP  （TableBase 已提供）
    """

    __tablename__ = "tb_shop"

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
        comment="主键",
    )
    name: Mapped[str] = mapped_column(
        String(128), nullable=False, comment="商铺名称"
    )
    type_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), nullable=False, comment="商铺类型的id"
    )
    images: Mapped[str] = mapped_column(
        String(1024), nullable=False, comment="商铺图片，多个图片以','隔开"
    )
    area: Mapped[str | None] = mapped_column(
        String(128), nullable=True, default=None, comment="商圈，例如陆家嘴"
    )
    address: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="地址"
    )
    x: Mapped[float] = mapped_column(
        DOUBLE(unsigned=True), nullable=False, comment="经度"
    )
    y: Mapped[float] = mapped_column(
        DOUBLE(unsigned=True), nullable=False, comment="维度"
    )
    avg_price: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), nullable=True, default=None, comment="均价，取整数"
    )
    sold: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="销量"
    )
    comments: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="评论数量"
    )
    score: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="评分，1~5分，乘10保存，避免小数"
    )
    open_hours: Mapped[str | None] = mapped_column(
        String(32), nullable=True, default=None, comment="营业时间，例如 10:00-22:00"
    )


class ShopModel(TableModel):
    """店铺接口返回模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="主键")
    name: str = Field(description="商铺名称")
    type_id: int = Field(description="商铺类型的id")
    images: str = Field(description="商铺图片，多个图片以','隔开")
    area: str | None = Field(default=None, description="商圈，例如陆家嘴")
    address: str = Field(description="地址")
    x: float = Field(description="经度")
    y: float = Field(description="维度")
    avg_price: int | None = Field(default=None, description="均价，取整数")
    sold: int = Field(description="销量")
    comments: int = Field(description="评论数量")
    score: int = Field(description="评分，1~5分，乘10保存，避免小数")
    open_hours: str | None = Field(default=None, description="营业时间，例如 10:00-22:00")
    create_time: datetime = Field(description="创建时间")
    update_time: datetime = Field(exclude=True, description="更新时间")
    is_deleted: bool = Field(default=False, exclude=True, description="是否删除")


class ShopUpdateReq(BaseModel):
    """更新店铺请求模型（PUT 入参）。

    所有业务字段都给 default，避免前端缺字段时 422。
    必填项交给 controller 层校验。
    继承 BaseModel 而不是 TableModel：
    - TableModel 强制要求 update_time / is_deleted / create_time
    - 入参请求体不包含这些字段，会触发 422
    """

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="主键")
    name: str | None = Field(default=None, description="商铺名称")
    type_id: int | None = Field(default=None, description="商铺类型的id")
    images: str | None = Field(default=None, description="商铺图片，多个图片以','隔开")
    area: str | None = Field(default=None, description="商圈，例如陆家嘴")
    address: str | None = Field(default=None, description="地址")
    x: float | None = Field(default=None, description="经度")
    y: float | None = Field(default=None, description="维度")
    avg_price: int | None = Field(default=None, description="均价，取整数")
    sold: int | None = Field(default=None, description="销量")
    comments: int | None = Field(default=None, description="评论数量")
    score: int | None = Field(default=None, description="评分")
    open_hours: str | None = Field(default=None, description="营业时间")
