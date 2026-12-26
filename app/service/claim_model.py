"""One isolated model worker per process. Only question strings cross the boundary."""

import asyncio
import json
import os
import sys
from pathlib import Path

from fastapi import HTTPException

from app.core.logger import logger
from voucher_agent.planner import route


class PlannerQueue:
    def __init__(self, predict, capacity=32, batch_size=4, window=0.008, timeout=120):
        self.predict = predict
        self.queue = asyncio.Queue(maxsize=capacity)
        self.batch_size = batch_size
        self.window = window
        self.timeout = timeout
        self.runner = None

    async def submit(self, text):
        result = asyncio.get_running_loop().create_future()
        try:
            self.queue.put_nowait((text, result))
        except asyncio.QueueFull:
            raise HTTPException(429, "模型队列已满，请稍后重试") from None
        if self.runner is None or self.runner.done():
            self.runner = asyncio.create_task(self._run())
        try:
            async with asyncio.timeout(self.timeout):
                return await result
        except TimeoutError:
            raise HTTPException(503, "意图解析超时，请重试") from None

    async def _run(self):
        while True:
            group = [await self.queue.get()]
            try:
                if self.window and self.queue.qsize() < self.batch_size - 1:
                    await asyncio.sleep(self.window)
                while len(group) < self.batch_size and not self.queue.empty():
                    group.append(self.queue.get_nowait())
                active = [(q, f) for q, f in group if not f.done()]
                if not active:
                    continue
                answers = await self.predict([q for q, _ in active])
                if not isinstance(answers, list) or len(answers) != len(active):
                    raise ValueError("invalid batch length")
                for (question, future), raw in zip(active, answers, strict=True):
                    if not future.done():
                        future.set_result(route(question, raw if isinstance(raw, str) else ""))
            except Exception as exc:
                # The next batch must be runnable even after a broken worker pipe.
                logger.warning("意图推理批次失败 %s", type(exc).__name__)
            finally:
                for _, future in group:
                    if not future.done():
                        future.set_exception(HTTPException(503, "本地模型暂不可用"))
                    self.queue.task_done()

    async def close(self):
        if self.runner:
            self.runner.cancel()
            await asyncio.gather(self.runner, return_exceptions=True)
        while not self.queue.empty():
            _, future = self.queue.get_nowait()
            if not future.done():
                future.set_exception(HTTPException(503, "模型服务关闭"))
            self.queue.task_done()


_worker = None
_queue = None


async def stop_worker():
    global _worker
    proc, _worker = _worker, None
    if proc is not None:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        await proc.wait()


async def close_model():
    global _queue
    if _queue:
        await _queue.close()
        _queue = None
    await stop_worker()


async def predict(questions):
    global _worker
    try:
        if _worker is None or _worker.returncode is not None:
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper()
                in {
                    "PATH",
                    "SYSTEMROOT",
                    "WINDIR",
                    "USERPROFILE",
                    "HOME",
                    "TEMP",
                    "TMP",
                    "APPDATA",
                    "LOCALAPPDATA",
                    "CUDA_PATH",
                    "SYSTEMDRIVE",
                    "PROGRAMFILES",
                }
            }
            env.update(PYTHONUTF8="1", HF_HUB_OFFLINE="1")
            path = Path(__file__).resolve().parents[2] / "voucher_agent" / "worker.py"
            _worker = await asyncio.create_subprocess_exec(
                os.getenv("VOUCHER_PYTHON", sys.executable),
                "-B",
                str(path),
                os.environ["VOUCHER_MODEL"],
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                env=env,
            )
        async with asyncio.timeout(120):
            _worker.stdin.write((json.dumps(questions) + "\n").encode())
            await _worker.stdin.drain()
            answers = json.loads(await _worker.stdout.readline())
        if not isinstance(answers, list) or len(answers) != len(questions):
            raise ValueError("unexpected model response")
        return answers
    except (Exception, asyncio.CancelledError):
        await stop_worker()
        raise


async def intent(question):
    global _queue
    if not os.getenv("VOUCHER_MODEL"):
        raise HTTPException(503, "未配置本地模型，请使用券列表或预览接口")
    if _queue is None:
        _queue = PlannerQueue(predict)
    return await _queue.submit(question)
