"""Independent from signed, free /claim campaigns."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Sale(Base):
    __tablename__ = "tb_flash_sale"
    voucher_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("tb_voucher.id"), primary_key=True, autoincrement=False
    )
    stock: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    ends_at: Mapped[datetime] = mapped_column(DateTime)


class FlashOrder(Base):
    __tablename__ = "tb_flash_order"
    __table_args__ = (
        UniqueConstraint("voucher_id", "user_id", name="uq_flash_buyer"),
        Index("ix_flash_user_time", "user_id", "created_at", "id"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    voucher_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("tb_flash_sale.voucher_id")
    )
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("tb_user.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime)
