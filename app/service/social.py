"""Durable follow/like relations and rebuildable Redis projections."""

from fastapi import HTTPException
from sqlalchemy import delete, select

from app.db import get_session
from app.models.mysql_model import Blog, User
from app.models.mysql_model.social import BlogLike, Follow
from app.service.redis_service.cache import ensure_index, invalidate

TTL = 1800
FEED_SIZE = 1000


async def users(ids):
    if not ids:
        return []
    async with get_session() as db:
        rows = await db.execute(
            select(User.id, User.nick_name, User.icon).where(
                User.id.in_(ids), User.is_deleted.is_(False)
            )
        )
        result = {row.id: dict(row._mapping) for row in rows}
    return [result[i] for i in ids if i in result]


async def follow(redis, uid, target, enabled):
    if uid == target:
        raise HTTPException(400, "不能关注自己")
    async with get_session() as db:
        # Serialize changes even for legacy tb_follow tables without a unique key.
        await db.get(User, uid, with_for_update=True)
        other = await db.get(User, target)
        if not other or other.is_deleted:
            raise HTTPException(404, "用户不存在")
        pair = (Follow.user_id == uid, Follow.follow_user_id == target)
        if not enabled:
            await db.execute(delete(Follow).where(*pair))
        elif not await db.scalar(select(Follow.id).where(*pair)):
            db.add(Follow(user_id=uid, follow_user_id=target))
    async with redis.pipeline() as pipe:
        invalidate(pipe, f"follow:{uid}", f"feed:{uid}")
        await pipe.execute()


async def following(redis, uid):
    key = f"follow:{uid}"

    async def build():
        async with get_session() as db:
            ids = (
                await db.scalars(select(Follow.follow_user_id).where(Follow.user_id == uid))
            ).all()

        def publish(pipe):
            pipe.delete(key).sadd(key, "_", *ids).expire(key, TTL)

        return publish

    await ensure_index(redis, key, build)
    return key


async def toggle(redis, uid, bid, enabled):
    async with get_session() as db:
        blog = await db.get(Blog, bid, with_for_update=True)
        if not blog or blog.is_deleted:
            raise HTTPException(404, "笔记不存在")
        like = await db.scalar(
            select(BlogLike).where(BlogLike.user_id == uid, BlogLike.blog_id == bid)
        )
        if enabled is None:
            enabled = like is None
        if enabled and not like:
            db.add(BlogLike(user_id=uid, blog_id=bid))
            blog.liked = (blog.liked or 0) + 1
        elif not enabled and like:
            await db.delete(like)
            blog.liked = max(0, (blog.liked or 0) - 1)
    async with redis.pipeline() as pipe:
        invalidate(pipe, f"likes:{bid}")
        await pipe.execute()
    return {"isLike": enabled, "liked": blog.liked}


async def top_likes(redis, bid):
    key = f"likes:{bid}"

    async def build():
        async with get_session() as db:
            blog = await db.get(Blog, bid)
            if not blog or blog.is_deleted:
                raise HTTPException(404, "笔记不存在")
            rows = await db.execute(
                select(BlogLike.user_id, BlogLike.id)
                .where(BlogLike.blog_id == bid)
                .order_by(BlogLike.id)
                .limit(5)
            )
            scores = {str(uid): seq for uid, seq in rows}

        def publish(pipe):
            pipe.delete(key)
            if scores:
                pipe.zadd(key, scores).expire(key, TTL + 5)
            pipe.set(key + ":ready", 1, ex=TTL)

        return publish

    await ensure_index(redis, key, build, exists=key + ":ready")
    return await users([int(i) for i in await redis.zrange(key, 0, 4)])


# Push to active inboxes only. A cold inbox rebuilds from MySQL on first read.
_PUSH = """
redis.call('del', KEYS[2])
if redis.call('exists', KEYS[1]) == 1 then
    redis.call('zadd', KEYS[1], ARGV[1], ARGV[2])
    redis.call('zremrangebyrank', KEYS[1], 0, -tonumber(ARGV[3])-1)
    redis.call('expire', KEYS[1], ARGV[4])
end
"""


async def push(redis, followers, bid, score):
    for start in range(0, len(followers), 300):
        async with redis.pipeline(transaction=False) as pipe:
            for uid in followers[start : start + 300]:
                key = f"feed:{uid}"
                pipe.eval(_PUSH, 2, key, key + ":lock", score, f"{bid:020d}", FEED_SIZE, TTL)
            await pipe.execute()


async def inbox(redis, uid, last_id, offset):
    key = f"feed:{uid}"

    async def build():
        from sqlalchemy import func

        async with get_session() as db:
            authors = select(Follow.follow_user_id).where(Follow.user_id == uid)
            rows = await db.execute(
                select(Blog.id, func.unix_timestamp(Blog.create_time))
                .where(Blog.user_id.in_(authors), Blog.is_deleted.is_(False))
                .order_by(Blog.create_time.desc(), Blog.id.desc())
                .limit(FEED_SIZE)
            )
            scores = {f"{bid:020d}": int(ts * 1000) for bid, ts in rows}

        def publish(pipe):
            # Negative sentinel keeps an empty inbox warm and out of the visible range.
            pipe.delete(key).zadd(key, {"_": -1, **scores}).expire(key, TTL)

        return publish

    await ensure_index(redis, key, build)
    page = await redis.zrevrangebyscore(key, last_id, 0, start=offset, num=2, withscores=True)
    if not page:
        return [], 0, 0
    floor = int(page[-1][1])
    consumed = sum(score == floor for _, score in page)
    return [int(i) for i, _ in page], floor, consumed + (offset if floor == last_id else 0)
