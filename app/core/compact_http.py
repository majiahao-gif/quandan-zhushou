"""Preserve the existing business authentication dependencies, without an extra per-response task."""

import logging, time
from starlette.requests import Request
from starlette.datastructures import MutableHeaders


class CompactHTTP:
    def __init__(self, app, refresh, authorize, logger):
        self.app = app
        self.refresh = refresh
        self.authorize = authorize
        self.logger = logger

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        start = time.perf_counter()

        async def headers(message):
            if message["type"] == "http.response.start":
                rid = getattr(request.state, "inference_id", None)
                if rid:
                    MutableHeaders(scope=message)["X-Inference-ID"] = rid
                if self.logger.isEnabledFor(logging.INFO):
                    route = getattr(scope.get("route"), "path", "unmatched")
                    self.logger.info(
                        "method=%s path=%s status_code=%s cost_ms=%.2f",
                        request.method,
                        route,
                        message["status"],
                        1000 * (time.perf_counter() - start),
                    )
            await send(message)

        async def forward(_):
            await self.app(scope, receive, headers)

        async def check(req):
            return await self.authorize(req, forward)

        rejected = await self.refresh(request, check)
        if rejected is not None:
            await rejected(scope, receive, headers)
