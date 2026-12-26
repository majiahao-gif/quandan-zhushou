from fastapi import APIRouter, Depends, Request
from redis.asyncio import Redis

from app.controller.user import UserController
from app.core.access import current_id
from app.core.redis_const import REDIS_KEY_USER_TOKEN
from app.db.init_redis import get_redis
from app.schemas.user import LoginForm
from app.service.activity import sign_key, streak, today
from app.util.response import Result

router = APIRouter(tags=["用户"])


@router.post("/code")
async def code(phone: str, redis: Redis = Depends(get_redis)):
    return await UserController.register_sms_send(phone, redis)


@router.post("/login")
async def login(login_form: LoginForm, redis: Redis = Depends(get_redis)):
    return await UserController.login(login_form, redis)


@router.post("/logout")
async def logout(request: Request):
    await request.state.redis.delete(f"{REDIS_KEY_USER_TOKEN}:{request.headers['Authorization']}")
    return Result.success()


@router.get("/me")
async def get_me(request: Request):
    return Result.success(data=request.state.user)


@router.post("/sign")
async def sign(request: Request):
    day = today()
    previous = await request.state.redis.setbit(sign_key(current_id(request), day), day.day - 1, 1)
    return Result.success(data={"date": day, "changed": not previous})


@router.get("/sign/count")
async def count(request: Request):
    return Result.success(data=await streak(request.state.redis, current_id(request), today()))


@router.get("/info/{user_id}")
async def profile(user_id: int):
    return await UserController.get_user_info(user_id, details=True)


@router.get("/{user_id}")
async def get_user_info(user_id: int):
    return await UserController.get_user_info(user_id)
