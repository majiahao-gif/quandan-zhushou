from datetime import datetime
from sqlalchemy import String, DateTime, UniqueConstraint, ForeignKey, func
from sqlalchemy.dialects.mysql import BIGINT, INTEGER
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base


class Campaign(Base):
    __tablename__ = "tb_claim_campaign"
    voucher_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), ForeignKey("tb_voucher.id"), primary_key=True, autoincrement=False
    )
    stock: Mapped[int] = mapped_column(INTEGER(unsigned=True))
    starts_at: Mapped[datetime] = mapped_column(DateTime)
    ends_at: Mapped[datetime] = mapped_column(DateTime)


class Claim(Base):
    __tablename__ = "tb_claim_order"
    __table_args__ = (UniqueConstraint("user_id", "voucher_id", name="uq_claim_user_voucher"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("tb_user.id"))
    voucher_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), ForeignKey("tb_voucher.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    used_at: Mapped[datetime | None] = mapped_column(DateTime)
