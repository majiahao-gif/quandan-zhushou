"""Send only a pseudonymous lane, task, text and correlation id to the local model."""

import os, uuid, re, hashlib, hmac, asyncio
import httpx
from fastapi import HTTPException
from voucher_agent.planner import route


def configured():
    return bool(os.getenv("VOUCHER_GATEWAY_KEY"))


from contextlib import asynccontextmanager


def make_pool():
    key = os.environ["VOUCHER_GATEWAY_KEY"]
    if len(key) < 32:
        raise RuntimeError("missing local inference key")
    port = int(os.getenv("VOUCHER_GATEWAY_PORT", "38681"))
    return httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}",
        trust_env=False,
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=16, keepalive_expiry=60),
        timeout=httpx.Timeout(120, connect=1, pool=2),
        headers={"Authorization": "Bearer " + key},
    )


@asynccontextmanager
async def borrow(request):
    pool = getattr(request.app.state, "voucher_pool", None) if request is not None else None
    if pool is None:
        async with make_pool() as local:
            yield local
    else:
        yield pool


async def predict(uid, question, kind="short", request=None):
    key = os.getenv("VOUCHER_GATEWAY_KEY", "")
    if len(key) < 32:
        raise HTTPException(503, "未配置本机推理网关")
    port = int(os.getenv("VOUCHER_GATEWAY_PORT", "38681"))
    rid = uuid.uuid4().hex
    if request is not None:
        request.state.inference_id = rid
    lane = hmac.new(key.encode(), str(uid).encode(), hashlib.sha256).hexdigest()[:24]
    question = re.sub(r"\d{10,}|[a-zA-Z0-9_-]{24,}|[\w.+-]+@[\w.-]+", "[已省略]", question)
    data = dict(tenant=lane, rid=rid, text=question, task=kind)
    async with borrow(request) as client:
        pending = asyncio.create_task(client.post("/infer", json=data))
        try:
            while not pending.done():
                await asyncio.wait([pending], timeout=0.08)
                if request is not None and await request.is_disconnected():
                    raise HTTPException(499, "客户端已离开")
            r = await pending
            if r.status_code == 429:
                raise HTTPException(429, "模型繁忙，请稍后重试")
            obj = r.raise_for_status().json()
            if obj["metrics"]["id"] != rid:
                raise ValueError("request mismatch")
            return obj
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise HTTPException(503, "本地推理不可用，请使用确定性查券") from exc
        finally:
            if not pending.done():
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)


async def plan(uid, question, request):
    obj = await predict(uid, question, request=request)
    return route(question, obj["output"])
