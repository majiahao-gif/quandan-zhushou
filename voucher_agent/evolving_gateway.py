"""Optional gateway entry. The ordinary service remains unchanged."""

import os, json
from contextlib import asynccontextmanager
from .gateway import build as original
from .decode_queue import Options, create_queue


def build(engine=None, policy=None, key=None):
    policy = policy or Options(**json.loads(os.getenv("VOUCHER_DECODE_OPTIONS", "{}")))
    app = original(engine=engine, policy=policy, key=key)
    previous = app.router.lifespan_context

    @asynccontextmanager
    async def startup(instance):
        async with previous(instance):
            if policy.decode:
                old = instance.state.queue
                await old.close()
                instance.state.queue = create_queue(old.engine, policy)
            yield

    app.router.lifespan_context = startup
    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        build(),
        host="127.0.0.1",
        port=int(os.getenv("VOUCHER_GATEWAY_PORT", "38681")),
        access_log=False,
    )
