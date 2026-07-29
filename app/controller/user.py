import random

from app.core.logger import logger
from app.models.mysql_model.user import UserModel
from app.schemas.user import LoginForm
from app.service.mysql_service.user import user_service
from app.service.redis_service import user_cache
from app.util.response import Result
from app.util.regex_utils import RegexUtils
from redis.asyncio import Redis
from fastapi import Request


class UserController:
    @staticmethod
    async def register_sms_send(phone: str,redis: Redis):
        # 校验手机号格式是否正确
        if RegexUtils.is_phone_invalid(phone):
            return Result.error(msg="手机号格式错误")

        # 校验验证码是否已发送
        code = await user_cache.get_user_code(phone,redis)
        if code:
            return Result.error(msg="您已发送验证码，请稍后重试")
        
        # 生成验证码
        code = random.randint(100000, 999999)
        logger.info("生成验证码成功: phone=%s code=%s", phone, code)

        # 存储验证码到redis
        await user_cache.set_user_code(phone,code,redis,60)

        return Result.success(msg="验证码已发送")

    @staticmethod
    async def login(login_form: LoginForm,redis: Redis):
        # 校验手机号格式是否正确
        if RegexUtils.is_phone_invalid(login_form.phone):
            return Result.error(msg="手机号格式错误")
        # 校验验证码是否正确
        code = await user_cache.get_user_code(login_form.phone,redis)
        if code != login_form.code:
            return Result.error(msg="验证码错误")
        logger.info("前端发送验证码：%s",login_form.code)
        logger.info("缓存验证码：%s",code)
        # 根据手机号查询用户是否存在（返回列表，最多一个结果）
        result, _ = await user_service.get_model_by_info(phone=login_form.phone)
        # 用户不存在，注册新用户
        if not result:
            logger.info("用户不存在，注册新用户: phone=%s", login_form.phone)
            user = await user_service.add_model(
                phone=login_form.phone,
                nick_name=f"用户_{login_form.phone[-4:]}",
                icon="",
            )
        else:
            user = result[0]
        # 生成用户唯一标识，用于缓存 key
        token = f"{user.uuid}-{user.phone}"
        # ORM 对象 → dict
        user = UserModel.model_validate(user).model_dump(mode="json")
        logger.info("用户数据: %s", user)
        # 将用户数据存储在缓存中，返回token
        token = await user_cache.set_user(token, user, redis,60*30)
        # 用户存在则登录成功
        return Result.success(msg="登录成功",data=token)
        
    @staticmethod
    async def get_me(request: Request,redis: Redis):
        """获取当前登录用户信息。"""
        logger.info("获取当前登录用户信息: %s", request.headers)
        # token_refresh_middleware 已把当前用户挂到 request.state.user
        # auth_required_middleware 已拦截未登录请求,所以这里一定存在
        headers = request.headers
        token = headers.get("Authorization")
        if not token:
            return Result.error(msg="token不能为空")
        user = await user_cache.get_user(token,redis)
        if not user:
            return Result.error(msg="用户不存在")
        logger.info("用户数据: %s", user)
        return Result.success(msg="获取成功", data=user)

    @staticmethod
    async def get_user_info(user_id: int):
        """根据用户 ID 查询用户详情。

        - 查不到 → 返回空(成功但 data 为 null)
        - 查到 → 返回 UserModel(create_time/update_time 已被 TableModel exclude)
        """
        logger.info("查询用户详情: user_id=%s", user_id)
        rows, _ = await user_service.get_model_by_info(id=user_id)

        if not rows:
            logger.info("用户不存在: user_id=%s", user_id)
            return Result.success(msg="用户不存在", data=None)

        user = rows[0]
        # 用 UserModel 转换,自动排除 update_time/is_deleted,datetime 转字符串
        data = UserModel.model_validate(user).model_dump(mode="json")
        logger.info("用户详情: %s", data)
        return Result.success(msg="查询成功", data=data)
        
