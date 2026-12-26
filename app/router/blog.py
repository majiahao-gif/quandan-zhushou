from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.controller import blog
from app.core.access import current_id
from app.service import social
from app.util.response import Result

router = APIRouter(tags=["探店笔记"])


class Post(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_strip_whitespace=True)
    shop_id: int = Field(alias="shopId", gt=0)
    title: str = Field(min_length=1, max_length=255)
    images: str = Field("", max_length=2048)
    content: str = Field(min_length=1, max_length=2048)


@router.post("")
async def publish(body: Post, request: Request):
    return Result.success(data=await blog.publish(request.state.redis, current_id(request), body))


@router.get("/hot")
async def hot(request: Request, current: int = Query(1, ge=1)):
    viewer = getattr(request.state, "user", {}).get("id")
    return Result.success(data=await blog.query(viewer, current=current))


@router.get("/of/me")
async def mine(request: Request, current: int = Query(1, ge=1)):
    uid = current_id(request)
    return Result.success(data=await blog.query(uid, author=uid, current=current))


@router.get("/of/user")
async def by_user(request: Request, id: int = Query(gt=0), current: int = Query(1, ge=1)):
    return Result.success(data=await blog.query(current_id(request), author=id, current=current))


@router.get("/of/follow")
async def feed(
    request: Request,
    last_id: int = Query(2**53 - 1, alias="lastId", ge=0),
    offset: int = Query(0, ge=0),
):
    uid = current_id(request)
    ids, floor, consumed = await social.inbox(request.state.redis, uid, last_id, offset)
    data = await blog.query(uid, ids=ids, feed=True)
    return Result.success(data={"list": data, "minTime": floor, "offset": consumed})


@router.put("/like/{bid}")
async def like(request: Request, bid: int, enabled: bool | None = None):
    return Result.success(
        data=await social.toggle(request.state.redis, current_id(request), bid, enabled)
    )


@router.get("/likes/{bid}")
async def top(request: Request, bid: int):
    return Result.success(data=await social.top_likes(request.state.redis, bid))


@router.get("/{bid}")
async def detail(request: Request, bid: int):
    rows = await blog.query(current_id(request), ids=[bid])
    return Result.success(data=rows[0]) if rows else Result.error("笔记不存在", status_code=404)
