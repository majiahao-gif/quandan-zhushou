from redis.asyncio import Redis

from app.core.redis_const import REDIS_KEY_USER_CODE, REDIS_KEY_USER_TOKEN


async def get_user_code(phone: str, redis: Redis):
    return await redis.get(f"{REDIS_KEY_USER_CODE}:{phone}")


async def set_user_code(phone: str, code: str, redis: Redis, ex: int = 60):
    return await redis.eval(
        """
        if not redis.call('SET',KEYS[1],ARGV[1],'EX',ARGV[2],'NX') then return 0 end
        redis.call('DEL',KEYS[2])
        return 1
    """,
        2,
        f"{REDIS_KEY_USER_CODE}:{phone}",
        f"code:tries:{phone}",
        code,
        ex,
    )


async def consume_code(phone, code, redis):
    return await redis.eval(
        """
        local value = redis.call('GET',KEYS[1])
        if not value then return 0 end
        if tonumber(redis.call('GET',KEYS[2]) or '0') >= 5 then return 0 end
        if value == ARGV[1] then
            redis.call('DEL', KEYS[2])
            return redis.call('DEL', KEYS[1])
        end
        redis.call('INCR',KEYS[2])
        redis.call('EXPIRE',KEYS[2],60)
        return 0
    """,
        2,
        f"{REDIS_KEY_USER_CODE}:{phone}",
        f"code:tries:{phone}",
        code,
    )


async def refresh(token, redis):
    key = f"{REDIS_KEY_USER_TOKEN}:{token}"
    async with redis.pipeline(transaction=True) as pipe:
        raw, _ = await pipe.hgetall(key).expire(key, 1800).execute()
    if not raw:
        return None
    raw["id"] = int(raw["id"])
    return raw


async def get_user(token: str, redis: Redis):
    raw = await redis.hgetall(f"{REDIS_KEY_USER_TOKEN}:{token}")
    if not raw:
        return None
    raw["id"] = int(raw["id"])
    return raw


async def set_user(token: str, user: dict, redis: Redis, ex: int = 60 * 30):
    key = f"{REDIS_KEY_USER_TOKEN}:{token}"
    async with redis.pipeline(transaction=True) as pipe:
        await pipe.hset(key, mapping=user).expire(key, ex).execute()
    return token
