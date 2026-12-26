from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.mysql_const import DEFAULT_PAGE_SIZE
from app.db import get_session
from app.models.mysql_model import Blog, BlogModel, Shop
from app.models.mysql_model.social import BlogLike, Follow
from app.service import social


async def publish(redis, uid, body):
    async with get_session() as db:
        shop = await db.get(Shop, body.shop_id)
        if not shop or shop.is_deleted:
            raise HTTPException(404, "店铺不存在")
        blog = Blog(user_id=uid, **body.model_dump())
        db.add(blog)
        await db.flush()
        ts = await db.scalar(
            select(func.unix_timestamp(Blog.create_time)).where(Blog.id == blog.id)
        )
    async with get_session() as db:
        followers = (
            await db.scalars(select(Follow.user_id).where(Follow.follow_user_id == uid))
        ).all()
    await social.push(redis, followers, blog.id, int(ts * 1000))
    return blog.id


async def query(viewer, *, author=None, current=1, ids=None, feed=False):
    if ids == []:
        return []
    stmt = select(Blog).where(Blog.is_deleted.is_(False))
    if ids is not None:
        stmt = stmt.where(Blog.id.in_(ids))
        if feed:
            stmt = stmt.where(
                Blog.user_id.in_(select(Follow.follow_user_id).where(Follow.user_id == viewer))
            )
    else:
        if author is not None:
            stmt = stmt.where(Blog.user_id == author).order_by(Blog.create_time.desc())
        else:
            stmt = stmt.order_by(Blog.liked.desc())
        stmt = (
            stmt.order_by(Blog.id.desc())
            .offset((current - 1) * DEFAULT_PAGE_SIZE)
            .limit(DEFAULT_PAGE_SIZE)
        )

    async with get_session() as db:
        rows = {b.id: b for b in await db.scalars(stmt)}
        liked = set()
        if viewer and rows:
            liked = set(
                await db.scalars(
                    select(BlogLike.blog_id).where(
                        BlogLike.user_id == viewer, BlogLike.blog_id.in_(rows)
                    )
                )
            )
    authors = {u["id"]: u for u in await social.users({b.user_id for b in rows.values()})}
    result = []
    for bid in ids or rows:
        if bid not in rows:
            continue
        blog = rows[bid]
        user = authors.get(blog.user_id, {})
        data = BlogModel.model_validate(blog).model_dump(mode="json")
        data.update(name=user.get("nick_name", ""), icon=user.get("icon", ""), isLike=bid in liked)
        result.append(data)
    return result
