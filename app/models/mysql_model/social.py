from datetime import datetime

from sqlalchemy import DateTime, Index, UniqueConstraint, func
from sqlalchemy.dialects.mysql import BIGINT
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Follow(Base):
    __tablename__ = "tb_follow"
    __table_args__ = (
        UniqueConstraint("user_id", "follow_user_id", name="uq_follow_pair"),
        Index("ix_follow_target", "follow_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True))
    follow_user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True))
    create_time: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class BlogLike(Base):
    __tablename__ = "tb_blog_like"
    __table_args__ = (UniqueConstraint("blog_id", "user_id", name="uq_like_pair"),)

    id: Mapped[int] = mapped_column(BIGINT(unsigned=True), primary_key=True)
    blog_id: Mapped[int] = mapped_column(BIGINT(unsigned=True))
    user_id: Mapped[int] = mapped_column(BIGINT(unsigned=True))
