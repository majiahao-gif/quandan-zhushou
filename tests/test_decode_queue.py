import asyncio
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
from voucher_agent.decode_queue import Options, create_queue, DecodeQueue
from voucher_agent.dispatch import Dispatcher, Job
from voucher_agent.evolving_gateway import build


def options(**kwargs):
    return Options(**dict(dict(decode=True, window_ms=0, size=6, wait_ms=120), **kwargs))


class Engine:
    def prepare(self, kind, text):
        return text, len(text)

    async def generate(self, jobs):
        return [(j.prompt, 2 if j.kind == "rule" else 14) for j in jobs]


class TestDecode(unittest.IsolatedAsyncioTestCase):
    def test_bounds(self):
        for kwargs in (
            dict(window_ms=1),
            dict(tenant=16),
            dict(quick=5),
            dict(wait_ms=161),
            dict(quick=False),
            dict(size=10),
            dict(budget=20400),
            dict(blend=-1),
        ):
            with self.assertRaises(ValueError):
                options(**kwargs)
        self.assertIs(type(create_queue(Engine(), Options())), Dispatcher)
        with self.assertRaises(TypeError):
            options(cmd="forbidden")

    def job(self, k, n, age, due=15):
        return Job(
            "t", k, "hello", n, 10 - age, due, asyncio.get_running_loop().create_future(), str(n)
        )

    async def test_deadline_and_cancellation(self):
        d = create_queue(Engine(), options())
        short = self.job("short", 76, 0.01)
        rule = self.job("rule", 30, 0.005)
        with patch("voucher_agent.decode_queue.time.monotonic", return_value=10):
            d.queue = [short]
            self.assertEqual(d.choose(), [])
            d.queue.append(rule)
            self.assertEqual(d.choose(), [rule])
            short.due = 10.11
            self.assertEqual(d.choose(), [short])
            short.due = 9.99
            self.assertEqual(d.choose(), [rule])
            rule.future.cancel()
            self.assertEqual(d.choose(), [])

    async def test_aged_and_padded_cost(self):
        d = create_queue(Engine(), options(tokens=768))
        first = self.job("short", 240, 0.7)
        last = self.job("short", 260, 0.01)
        rule = self.job("rule", 50, 0.01)
        d.queue = [rule, last, self.job("short", 500, 0.03), first]
        with patch("voucher_agent.decode_queue.time.monotonic", return_value=10):
            self.assertEqual(d.choose(), [first, last])
            self.assertEqual(d.decisions[-1]["padded"], 600)

    async def test_close(self):
        d = create_queue(Engine(), options())
        fut = asyncio.create_task(d.submit("x", "short", "check"))
        await asyncio.sleep(0)
        await d.close()
        with self.assertRaises(HTTPException) as cm:
            await fut
        self.assertEqual(cm.exception.status_code, 503)
        self.assertFalse(d.inflight)

    async def test_live_jobs(self):
        d = create_queue(Engine(), options())
        try:
            actual = await asyncio.gather(
                *(d.submit(str(i), "short" if i % 3 else "rule", str(i)) for i in range(18))
            )
            self.assertEqual([x["output"] for x in actual], list(map(str, range(18))))
            self.assertEqual(len(d.events), 18)
            self.assertTrue(all(0 < x["batch"] <= 6 for x in d.events))
            with self.assertRaises(HTTPException) as cm:
                await d.submit("a", "short", "x" * 729)
            self.assertEqual(cm.exception.status_code, 413)
            self.assertFalse(d.inflight)
        finally:
            await d.close()

    def test_route_and_private_controls(self):
        for policy in (Options(), options()):
            key = "d" * 40
            app = build(engine=Engine(), policy=policy, key=key)
            with TestClient(app) as c:
                self.assertEqual(
                    type(app.state.queue), DecodeQueue if policy.decode else Dispatcher
                )
                payload = dict(task="rule", tenant="e" * 16, text="test", rid="f" * 32)
                self.assertEqual(c.post("/infer", json=payload).status_code, 403)
                headers = {"Authorization": "Bearer " + key}
                self.assertEqual(
                    c.post("/infer", json=payload, headers=headers).json()["output"], "test"
                )
                self.assertEqual(c.post("/bench/switch", json={}, headers=headers).status_code, 404)
                self.assertEqual(
                    c.post("/infer", json=dict(payload, decode=True), headers=headers).status_code,
                    422,
                )
            self.assertTrue(app.state.queue.closed)
