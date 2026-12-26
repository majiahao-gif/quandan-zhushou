"""Bounded single-flight rebuilds for Strings, GEO, Sets and Sorted Sets."""

import asyncio
import random
import time
from uuid import uuid4

from fastapi import HTTPException
from redis.exceptions import WatchError


async def ensure_index(redis, key, build, *, exists=None, wait=True):
    """Publish only if our lease survived. Writers delete both index and lease."""
    lock = key + ":lock"
    marker = exists or key
    deadline = time.monotonic() + 3
    while not await redis.exists(marker):
        if time.monotonic() > deadline:
            raise HTTPException(503, "缓存重建繁忙，请重试")
        token = uuid4().hex
        if not await redis.set(lock, token, nx=True, ex=15):
            if not wait:
                return
            await asyncio.sleep(random.uniform(0.02, 0.06))
            continue
        try:
            if await redis.exists(marker):
                return
            # Do not hold a Redis connection while waiting on MySQL.
            publish = await build()
            async with redis.pipeline() as pipe:
                await pipe.watch(lock)
                if await pipe.get(lock) != token:
                    continue
                pipe.multi()
                publish(pipe)
                pipe.delete(lock)
                await pipe.execute()
                return
        except WatchError:
            continue
        finally:
            await redis.eval(
                "if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) end",
                1,
                lock,
                token,
            )


def invalidate(pipe, *keys):
    for key in keys:
        pipe.delete(key, key + ":lock", key + ":ready")
