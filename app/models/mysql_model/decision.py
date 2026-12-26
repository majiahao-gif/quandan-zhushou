"""Append-only rule revisions. Only trusted operations may publish structured terms."""

from datetime import datetime
from sqlalchemy import String, DateTime, Integer, JSON, Text, func
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base


class PolicyVersion(Base):
    __tablename__ = "tb_offer_version"
    voucher_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=False
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(BIGINT(unsigned=True), index=True)
    rule: Mapped[dict] = mapped_column(JSON)
    price: Mapped[int | None] = mapped_column(Integer)
    servings: Mapped[int | None] = mapped_column(Integer)
    recorded: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Clause(Base):
    __tablename__ = "tb_offer_clause"
    voucher_id: Mapped[int] = mapped_column(
        BIGINT(unsigned=True), primary_key=True, autoincrement=False
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    fragment: Mapped[str] = mapped_column(String(80), primary_key=True)
    shop_id: Mapped[int] = mapped_column(BIGINT(unsigned=True))
    source: Mapped[str] = mapped_column(String(40))
    body: Mapped[str] = mapped_column(Text)
    authority: Mapped[int] = mapped_column(Integer)
    reference: Mapped[str | None] = mapped_column(String(80))
    effective: Mapped[datetime] = mapped_column(DateTime)
    expires: Mapped[datetime] = mapped_column(DateTime)


class Snapshot(Base):
    __tablename__ = "tb_claim_snapshot"
    order_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON)


class DecisionLog(Base):
    __tablename__ = "tb_offer_audit"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    owner: Mapped[int] = mapped_column(BIGINT(unsigned=True), index=True)
    action: Mapped[str] = mapped_column(String(16))
    evidence_count: Mapped[int] = mapped_column(Integer)
    feedback: Mapped[str | None] = mapped_column(String(24))
    created: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
