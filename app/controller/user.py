import secrets

from redis.asyncio import Redis
from sqlalchemy import func, select

from app.core.logger import logger
from app.db import get_session
from app.models.mysql_model.social import Follow
from app.models.mysql_model.user import UserInfo, UserModel
from app.schemas.user import LoginForm
from app.service.mysql_service.user import user_service
from app.service.redis_service import user_cache
from app.util.regex_utils import RegexUtils
from app.util.response import Result


class UserController:
    @staticmethod
    async def register_sms_send(phone: str, redis: Redis):
        # 校验手机号格式是否正确
        if RegexUtils.is_phone_invalid(phone):
            return Result.error(msg="手机号格式错误")

        # 校验验证码是否已发送
        code = await user_cache.get_user_code(phone, redis)
        if code:
            return Result.error(msg="您已发送验证码，请稍后重试")

        # 生成验证码
        code = str(100000 + secrets.randbelow(900000))

        # 存储验证码到redis
        if not await user_cache.set_user_code(phone, code, redis, 60):
            return Result.error(msg="您已发送验证码，请稍后重试")

        return Result.success(msg="验证码已发送")

    @staticmethod
    async def login(login_form: LoginForm, redis: Redis):
        # 校验手机号格式是否正确
        if RegexUtils.is_phone_invalid(login_form.phone):
            return Result.error(msg="手机号格式错误")
        # 校验验证码是否正确
        if not await user_cache.consume_code(login_form.phone, login_form.code, redis):
            return Result.error(msg="验证码错误")
        # 根据手机号查询用户是否存在（返回列表，最多一个结果）
        result, _ = await user_service.get_model_by_info(phone=login_form.phone)
        # 用户不存在，注册新用户
        if not result:
            logger.info("注册新用户")
            user = await user_service.add_model(
                phone=login_form.phone,
                nick_name=f"用户_{login_form.phone[-4:]}",
                icon="",
            )
        else:
            user = result[0]
        if user.is_deleted:
            return Result.error("用户不可用", status_code=403)
        # 生成用户唯一标识，用于缓存 key
        token = secrets.token_urlsafe(32)
        # ORM 对象 → dict
        user = UserModel.model_validate(user).model_dump(mode="json")
        # 将用户数据存储在缓存中，返回token
        token = await user_cache.set_user(token, user, redis, 60 * 30)
        # 用户存在则登录成功
        return Result.success(msg="登录成功", data=token)

    @staticmethod
    async def get_user_info(user_id: int, *, details=False):
        rows, _ = await user_service.get_model_by_info(id=user_id, is_deleted=False)
        if not rows:
            return Result.success(msg="用户不存在", data=None)
        user = rows[0]
        data = {"id": user.id, "nick_name": user.nick_name, "icon": user.icon}
        if details:
            async with get_session() as db:
                info = await db.get(UserInfo, user_id)
                fans = (
                    select(func.count()).select_from(Follow).where(Follow.follow_user_id == user_id)
                )
                follows = select(func.count()).select_from(Follow).where(Follow.user_id == user_id)
                counts = (
                    await db.execute(select(fans.scalar_subquery(), follows.scalar_subquery()))
                ).one()
            data.update(
                create_time=user.create_time,
                city=info.city if info else None,
                introduce=info.introduce if info else None,
                level=info.level if info else 0,
                fans=counts[0],
                followee=counts[1],
            )
        return Result.success(data=data)
