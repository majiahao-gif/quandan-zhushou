from fastapi import APIRouter, Request

from app.core.access import current_id
from app.service import social
from app.util.response import Result

router = APIRouter(tags=["关注"])


@router.put("/{target}/{enabled}")
async def follow(request: Request, target: int, enabled: bool):
    await social.follow(request.state.redis, current_id(request), target, enabled)
    return Result.success(data=enabled)


@router.get("/or/not/{target}")
async def check(request: Request, target: int):
    redis = request.state.redis
    key = await social.following(redis, current_id(request))
    return Result.success(data=bool(await redis.sismember(key, target)))


@router.get("/common/{target}")
async def common(request: Request, target: int):
    redis = request.state.redis
    first = await social.following(redis, current_id(request))
    second = await social.following(redis, target)
    ids = await redis.sinter(first, second)
    return Result.success(data=await social.users(sorted(int(i) for i in ids if i != "_")))
