from datetime import date, datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))


def today():
    return datetime.now(CST).date()


def sign_key(uid: int, day: date):
    return f"sign:{uid}:{day:%Y%m}"


async def streak(redis, uid: int, day: date) -> int:
    """从今天倒序统计，遇到未签日结束。按月读取，支持跨年和闰日。"""
    count = 0
    while True:
        bits = (
            await redis.execute_command("BITFIELD_RO", sign_key(uid, day), "GET", f"u{day.day}", 0)
        )[0]
        for _ in range(day.day):
            if not bits & 1:
                return count
            count += 1
            bits >>= 1
        day = day.replace(day=1) - timedelta(days=1)


async def visit(redis, shop_id: int, uid: int):
    key = f"uv:shop:{shop_id}:{today()}"
    async with redis.pipeline() as pipe:
        await pipe.pfadd(key, str(uid)).expire(key, 32 * 86400).execute()
