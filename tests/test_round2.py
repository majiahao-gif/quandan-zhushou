"""Regression for the pooled transport and compact middleware without requiring live stores."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
from fastapi import HTTPException
from starlette.requests import Request
from app.core.compact_http import CompactHTTP
from app.core.auth_middleware import auth_required_middleware, token_refresh_middleware
from app.service import inference


class Pipeline(unittest.IsolatedAsyncioTestCase):
    async def test_scope_and_error(self):
        from starlette.responses import JSONResponse

        async def route(scope, receive, send):
            req = Request(scope, receive)
            self.assertEqual(req.state.user["id"], 8)
            req.state.inference_id = "a" * 32
            await JSONResponse({"ok": True})(scope, receive, send)

        import logging

        app = CompactHTTP(
            route, token_refresh_middleware, auth_required_middleware, logging.getLogger("case")
        )
        fake = AsyncMock()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://test"
        ) as client:
            result = await client.post("/claim/confirm", json={"decision": "confirm"})
            self.assertEqual(result.status_code, 401)
            with (
                patch("app.core.auth_middleware.get_redis", return_value=fake),
                patch(
                    "app.core.auth_middleware.user_cache.refresh", return_value={"id": 8}
                ) as logged_in,
            ):
                result = await client.post("/claim/ask", headers={"Authorization": "lab"})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.headers["X-Inference-ID"], "a" * 32)
                logged_in.assert_awaited_once_with("lab", fake)

    async def test_shared_client_not_shared_identity(self):
        events = []

        async def run(req):
            import json

            data = json.loads(req.content)
            events.append(data)
            if "first" in data["text"]:
                await asyncio.sleep(0.03)
            return httpx.Response(
                200, json={"metrics": {"id": data["rid"]}, "output": data["text"]}
            )

        with patch.dict("os.environ", VOUCHER_GATEWAY_KEY="p" * 48):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(run), base_url="http://test"
            ) as pool:
                app = SimpleNamespace(state=SimpleNamespace(voucher_pool=pool))
                reqs = [
                    SimpleNamespace(
                        state=SimpleNamespace(),
                        app=app,
                        is_disconnected=AsyncMock(return_value=False),
                    )
                    for _ in range(2)
                ]
                results = await asyncio.gather(
                    inference.predict(12, "first 00000000000", request=reqs[0]),
                    inference.predict(33, "second", request=reqs[1]),
                )
                self.assertEqual([r["output"] for r in results], ["first [已省略]", "second"])
                self.assertEqual(len({x["tenant"] for x in events}), 2)
                self.assertFalse(pool.is_closed)
                for r, req in zip(results, reqs):
                    self.assertEqual(r["metrics"]["id"], req.state.inference_id)

    async def test_wrong_id_rejected(self):
        def run(req):
            return httpx.Response(200, json={"metrics": {"id": "wrong"}, "output": "invalid"})

        with patch.dict("os.environ", VOUCHER_GATEWAY_KEY="x" * 40):
            async with httpx.AsyncClient(
                transport=httpx.MockTransport(run), base_url="http://test"
            ) as pool:
                request = SimpleNamespace(
                    app=SimpleNamespace(state=SimpleNamespace(voucher_pool=pool)),
                    state=SimpleNamespace(),
                    is_disconnected=AsyncMock(return_value=False),
                )
                with self.assertRaises(HTTPException) as err:
                    await inference.predict(1, "x", request=request)
                self.assertEqual(err.exception.status_code, 503)
