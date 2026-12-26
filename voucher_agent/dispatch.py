"""One bounded, single-consumer scheduler. Started batches always finish as a unit."""

from __future__ import annotations
import asyncio, math, time, uuid
from dataclasses import dataclass
from collections import Counter, deque
from fastapi import HTTPException

MODES = ("fifo", "fixed", "bucket", "tokens", "aging", "deadline", "adaptive")


@dataclass(frozen=True)
class Policy:
    mode: str = "fixed"
    size: int = 4
    window_ms: float = 8
    tokens: int = 3072
    capacity: int = 32
    tenant: int = 12
    budget: int = 20000
    age_ms: float = 600
    bucket: int = 128

    def __post_init__(self):
        if not (
            self.mode in MODES
            and 1 <= self.size <= 6
            and 0 <= self.window_ms <= 20
            and 768 <= self.tokens <= 4096
            and 1 <= self.capacity <= 48
            and 1 <= self.tenant <= 16
            and 50 <= self.age_ms <= 2500
            and 32 <= self.bucket <= 512
            and 768 <= self.budget <= 40000
        ):
            raise ValueError("invalid policy")


@dataclass(eq=False)
class Job:
    uid: str
    kind: str
    prompt: str
    count: int
    at: float
    due: float
    future: asyncio.Future
    rid: str
    stage: str = "queued"
    queued_ms: float = 0.0


class Dispatcher:
    def __init__(self, engine, policy=Policy()):
        self.engine = engine
        self.policy = policy
        self.queue = []
        self.wake = asyncio.Event()
        self.inflight = Counter()
        self.rates = {}
        self.events = deque(maxlen=2048)
        self.stats = Counter()
        self.runner = None
        self.closed = False
        self.reserve = 40

    def record(self, job, status, **kw):
        r = dict(
            id=job.rid,
            kind=job.kind,
            status=status,
            stage=job.stage,
            tokens_in=job.count,
            queue_ms=job.queued_ms if job.stage != "queued" else 1000 * (time.monotonic() - job.at),
            total_ms=(time.monotonic() - job.at) * 1000,
            policy=self.policy.mode,
            **kw,
        )
        self.stats[(job.kind, status)] += 1
        self.events.append(r)
        return r

    async def submit(self, tenant, kind, text, timeout=120.0, rid=None):
        if kind not in ("short", "rule", "offline") or not 0 < timeout <= 120 or len(text) > 3000:
            raise HTTPException(422, "任务类型、时限或长度无效")
        start = time.monotonic()
        prompt, count = self.engine.prepare(kind, text)
        job = Job(
            tenant,
            kind,
            prompt,
            count,
            start,
            start + timeout,
            asyncio.get_running_loop().create_future(),
            rid or uuid.uuid4().hex,
        )
        p = self.policy

        def reject(code, why):
            self.record(job, why)
            raise HTTPException(code, why)

        if self.closed:
            reject(503, "closed")
        if count + self.reserve > min(768, p.tokens):
            reject(413, "oversize")
        if len(self.queue) >= p.capacity:
            reject(429, "full")
        if self.inflight[tenant] >= p.tenant:
            reject(429, "tenant")
        if len(self.rates) > 1024:
            self.rates = {u: v for u, v in self.rates.items() if v and v[-1][0] > start - 60}
            if len(self.rates) > 1024 and tenant not in self.rates:
                reject(429, "rate_capacity")
        rate = self.rates.setdefault(tenant, deque())
        while rate and rate[0][0] < start - 60:
            rate.popleft()
        if sum(t for _, t in rate) + count + self.reserve > p.budget:
            reject(429, "rate")
        rate.append((start, count + self.reserve))
        self.inflight[tenant] += 1
        self.queue.append(job)
        self.wake.set()
        if not self.runner or self.runner.done():
            self.runner = asyncio.create_task(self.run())
        try:
            return await asyncio.wait_for(job.future, max(0, job.due - time.monotonic()))
        except asyncio.CancelledError:
            self.record(job, "cancelled")
            raise
        except asyncio.TimeoutError:
            self.record(job, "timeout")
            raise HTTPException(504, "deadline") from None
        finally:
            if job in self.queue:
                self.queue.remove(job)
            self.inflight[tenant] -= 1
            if not self.inflight[tenant]:
                del self.inflight[tenant]

    def choose(self):
        p = self.policy
        now = time.monotonic()
        available = [j for j in self.queue if not j.future.done() and j.due > now]
        if not available:
            return []

        def priority(j):
            age = (now - j.at) * 1000 / p.age_ms
            if p.mode == "deadline":
                return (j.due, j.at)
            if p.mode in ("aging", "adaptive"):
                return (j.count / p.bucket + int(j.kind == "offline") - age, j.at)
            return (0, j.at)

        available.sort(key=priority)
        first = available[0]
        if p.mode in ("bucket", "adaptive"):
            available.sort(key=lambda j: abs(j.count // p.bucket - first.count // p.bucket))
        if p.mode == "tokens":
            available.sort(key=lambda j: abs(j.count - first.count))
        limit = 1 if p.mode == "fifo" else p.size
        batch = []
        max_t = 0
        for j in available:
            if len(batch) >= limit:
                break
            high = max(max_t, j.count)
            if (high + self.reserve) * (len(batch) + 1) > p.tokens:
                continue
            if p.mode == "bucket" and j.count // p.bucket != first.count // p.bucket:
                continue
            batch.append(j)
            max_t = high
        return batch

    async def run(self):
        while not self.closed:
            if not self.queue:
                self.wake.clear()
                await self.wake.wait()
                continue
            p = self.policy
            delay = p.window_ms / 1000
            if p.mode == "fifo" or len(self.queue) >= p.size:
                delay = 0
            if p.mode == "adaptive":
                delay = min(delay, 0.001) if len(self.queue) < 2 else delay * 0.5
            if delay:
                await asyncio.sleep(
                    min(delay, max(0, min(j.due for j in self.queue) - time.monotonic()))
                    if self.queue
                    else 0
                )
            batch = self.choose()
            if not batch:
                await asyncio.sleep(0.001)
                continue
            started = time.monotonic()
            for j in batch:
                self.queue.remove(j)
                j.stage = "running"
                j.queued_ms = 1000 * (started - j.at)
            try:
                output = await self.engine.generate(batch)
                if len(output) != len(batch) or any(
                    type(a) != tuple or len(a) != 2 for a in output
                ):
                    raise ValueError("invalid model batch")
                latency = (time.monotonic() - started) * 1000
                pad = 1 - sum(j.count for j in batch) / (len(batch) * max(j.count for j in batch))
                for j, (raw, n) in zip(batch, output):
                    if j.future.done():
                        continue
                    if time.monotonic() >= j.due:
                        j.future.set_exception(asyncio.TimeoutError())
                        continue
                    j.stage = "finished"
                    meta = self.record(
                        j, "ok", batch=len(batch), padding=pad, inference_ms=latency, tokens_out=n
                    )
                    j.future.set_result(dict(output=raw, metrics=meta))
            except Exception as e:
                reason = "oom" if "out of memory" in str(e).lower() else type(e).__name__
                for j in batch:
                    if not j.future.done():
                        self.record(j, reason)
                        j.future.set_exception(HTTPException(503, reason))

    async def close(self):
        self.closed = True
        for j in list(self.queue):
            if not j.future.done():
                self.record(j, "closed")
                j.future.set_exception(HTTPException(503, "closed"))
        self.queue.clear()
        self.wake.set()
        if self.runner:
            await self.runner


def prometheus(dispatcher):
    out = [f"voucher_queue_depth {len(dispatcher.queue)}"]
    for (kind, status), count in dispatcher.stats.items():
        out.append(f'voucher_jobs_total{{class="{kind}",status="{status}"}} {count}')
    return "\n".join(out) + "\n"
