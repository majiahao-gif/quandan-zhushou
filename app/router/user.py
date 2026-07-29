from fastapi import APIRouter, Depends, Path
from app.controller.user import UserController
from app.schemas.user import LoginForm
from redis.asyncio import Redis
from app.db.init_redis import get_redis
from fastapi import Request



router = APIRouter(tags=["user"])
@router.post("/code")
async def code(phone: str = None,redis: Redis = Depends(get_redis)):
    result = await UserController.register_sms_send(phone,redis)
    return result
    
@router.post("/login")
async def login(login_form: LoginForm,redis: Redis = Depends(get_redis)):
    result = await UserController.login(login_form,redis)
    return result

@router.get("/me")
async def get_me(request: Request,redis: Redis = Depends(get_redis)):
    result = await UserController.get_me(request,redis)
    return result

@router.get("/info/{user_id}")
async def get_user_info(user_id: int = Path(..., description="用户ID")):
    """根据用户 ID 查询用户详情。"""
    return await UserController.get_user_info(user_id)
