from datetime import datetime

from pydantic import ConfigDict, Field
from sqlalchemy import BigInteger, String
from sqlalchemy.dialects.mysql import BIGINT, TINYINT
from sqlalchemy.orm import Mapped, mapped_column

from .table_base import TableBase, TableModel


class Voucher(TableBase):
    """代金券/优惠券模型。

    对应 SQL（Navicat Dump `tb_voucher`）:
    - id           bigint UNSIGNED NOT NULL AUTO_INCREMENT
    - shop_id      bigint UNSIGNED NULL DEFAULT NULL
    - title        varchar(255) NOT NULL
    - sub_title    varchar(255) NULL DEFAULT NULL
    - rules        varchar(1024) NULL DEFAULT NULL
    - pay_value    bigint UNSIGNED NOT NULL
    - actual_value bigint NOT NULL
    - type         tinyint UNSIGNED NOT NULL DEFAULT 0
    - status       tinyint UNSIGNED NOT NULL DEFAULT 1
    - create_time  timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP  （TableBase 已提供）
    - update_time  timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP  （TableBase 已提供）
    """

    __tablename__ = "tb_voucher"

    id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True),
        primary_key=True,
        autoincrement=True,
        comment="主键",
    )
    shop_id: Mapped[int | None] = mapped_column(
        BIGINT(unsigned=True), nullable=True, default=None, comment="商铺id"
    )
    title: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="代金券标题"
    )
    sub_title: Mapped[str | None] = mapped_column(
        String(255), nullable=True, default=None, comment="副标题"
    )
    rules: Mapped[str | None] = mapped_column(
        String(1024), nullable=True, default=None, comment="使用规则"
    )
    pay_value: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), nullable=False, comment="支付金额，单位是分。例如200代表2元"
    )
    actual_value: Mapped[int] = mapped_column(
        BigInteger, nullable=False, comment="抵扣金额，单位是分。例如200代表2元"
    )
    type: Mapped[int] = mapped_column(
        TINYINT(unsigned=True), nullable=False, default=0, comment="0,普通券；1,秒杀券"
    )
    status: Mapped[int] = mapped_column(
        TINYINT(unsigned=True), nullable=False, default=1, comment="1,上架; 2,下架; 3,过期"
    )


class VoucherModel(TableModel):
    """代金券接口返回模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="主键")
    shop_id: int | None = Field(default=None, description="商铺id")
    title: str = Field(description="代金券标题")
    sub_title: str | None = Field(default=None, description="副标题")
    rules: str | None = Field(default=None, description="使用规则")
    pay_value: int = Field(description="支付金额，单位是分")
    actual_value: int = Field(description="抵扣金额，单位是分")
    type: int = Field(description="0,普通券；1,秒杀券")
    status: int = Field(description="1,上架; 2,下架; 3,过期")
    create_time: datetime = Field(description="创建时间")
    update_time: datetime = Field(exclude=True, description="更新时间")
    is_deleted: bool = Field(default=False, exclude=True, description="是否删除")
