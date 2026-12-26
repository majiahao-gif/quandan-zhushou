import asyncio
import json
import unittest
from unittest.mock import AsyncMock

from fastapi import HTTPException

from app.service.claim_model import PlannerQueue


def output(n):
    return json.dumps({"action": "list", "id": n})


class QueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_during_batch(self):
        started = asyncio.Event()
        resume = asyncio.Event()

        async def blocked(q):
            started.set()
            await resume.wait()
            return [output(1), output(2)]

        queue = PlannerQueue(blocked)
        self.addAsyncCleanup(queue.close)
        first, second = [asyncio.create_task(queue.submit(f"看看{i}号店的券")) for i in (1, 2)]
        await asyncio.wait_for(started.wait(), 1)
        first.cancel()
        resume.set()
        with self.assertRaises(asyncio.CancelledError):
            await first
        self.assertEqual((await second).id, 2)

    async def test_overload_then_recover(self):
        started, resume = asyncio.Event(), asyncio.Event()

        async def blocked(q):
            started.set()
            await resume.wait()
            return [output(1)]

        queue = PlannerQueue(blocked, capacity=1, batch_size=1)
        self.addAsyncCleanup(queue.close)
        first = asyncio.create_task(queue.submit("查1号店的券"))
        await asyncio.wait_for(started.wait(), 1)
        next_one = asyncio.create_task(queue.submit("查1号店的券"))
        await asyncio.sleep(0)
        with self.assertRaises(HTTPException) as exc:
            await queue.submit("查1号店的券")
        self.assertEqual(exc.exception.status_code, 429)
        resume.set()
        self.assertEqual([p.id for p in await asyncio.gather(first, next_one)], [1, 1])

    async def test_broken_reply_and_id_binding(self):
        predict = AsyncMock(side_effect=[OSError(), [], [output(2)], [output(1)]])
        queue = PlannerQueue(predict, window=0)
        self.addAsyncCleanup(queue.close)
        for _ in range(2):
            with self.assertRaises(HTTPException) as e:
                await queue.submit("看看1号店的券")
            self.assertEqual(e.exception.status_code, 503)
        self.assertEqual((await queue.submit("看看1号店的券")).action, "clarify")
        self.assertEqual((await queue.submit("看看1号店的券")).id, 1)

    async def test_timeout_and_shutdown(self):
        started = asyncio.Event()

        async def blocked(q):
            started.set()
            await asyncio.Event().wait()

        queue = PlannerQueue(blocked, timeout=0.05, window=0)
        with self.assertRaises(HTTPException) as exc:
            await queue.submit("查1号店的券")
        self.assertEqual(exc.exception.status_code, 503)
        self.assertTrue(started.is_set())
        waiting = asyncio.create_task(queue.submit("查2号店的券"))
        await asyncio.sleep(0)
        await queue.close()
        with self.assertRaises(HTTPException) as exc:
            await waiting
        self.assertEqual(exc.exception.status_code, 503)
