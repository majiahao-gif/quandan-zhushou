from redis.asyncio import Redis
from app.core.redis_const import REDIS_KEY_USER_CODE, REDIS_KEY_USER_TOKEN
from app.core.logger import logger
from app.util.redis_hash_cache import get_hash_object, set_hash_object


async def get_user_code(phone: str, redis: Redis):
    return await redis.get(f"{REDIS_KEY_USER_CODE}:{phone}")


async def set_user_code(phone: str, code: str, redis: Redis, ex: int = 60):
    await redis.set(f"{REDIS_KEY_USER_CODE}:{phone}", code, ex=ex)


async def get_user(token: str, redis: Redis):
    return await get_hash_object(redis, f"{REDIS_KEY_USER_TOKEN}:{token}")


async def set_user(token: str, user: dict, redis: Redis, ex: int = 60*30):
    logger.info("设置用户缓存: user=%s", user)
    await set_hash_object(redis, f"{REDIS_KEY_USER_TOKEN}:{token}", user, ex=ex)
    logger.info("设置用户缓存成功: token=%s", token)
    return token
