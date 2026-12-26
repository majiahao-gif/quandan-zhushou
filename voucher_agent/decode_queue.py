"""Optional decode-aware batching. Retains Dispatcher admission, cancellation, accounting and shutdown."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from statistics import mean
import time

from .dispatch import Dispatcher, Policy


@dataclass(frozen=True)
class Options(Policy):
    decode: bool = False
    wait_ms: int = 0
    quorum: int = 4
    quick: int = 1
    blend: int = 0
    history: bool = True

    def __post_init__(self):
        super().__post_init__()
        if type(self.decode) is not bool or type(self.history) is not bool:
            raise ValueError("expected boolean switches")
        if any(
            type(n) is not int
            for n in (
                self.size,
                self.wait_ms,
                self.quorum,
                self.quick,
                self.blend,
                self.tokens,
                self.capacity,
                self.tenant,
                self.budget,
            )
        ):
            raise ValueError("integer options required")
        if not (
            0 <= self.wait_ms <= 160
            and 1 <= self.quorum <= 6
            and 0 <= self.quick <= 3
            and 0 <= self.blend <= 2
        ):
            raise ValueError("invalid decode policy")
        if self.decode and (self.mode != "fixed" or self.window_ms != 0 or self.age_ms < 180):
            raise ValueError("decode controller owns one wait interval")
        if (self.capacity, self.tenant, self.budget) != (32, 12, 20000):
            raise ValueError("admission limits are immutable")


class DecodeQueue(Dispatcher):
    def __init__(self, engine, policy: Options):
        if not policy.decode:
            raise ValueError("explicit opt-in required")
        super().__init__(engine, policy)
        self.recent = {k: deque(maxlen=16) for k in ("rule", "short", "offline")}
        self.decisions = deque(maxlen=512)

    def record(self, job, status, **kw):
        if status == "ok":
            self.recent[job.kind].append((kw["tokens_out"], kw["inference_ms"]))
        return super().record(job, status, **kw)

    def choose(self):
        p = self.policy
        now = time.monotonic()
        available = [j for j in self.queue if not j.future.done() and j.due > now]
        if not available:
            return []
        predicted = {"rule": (2, 170), "short": (14, 780), "offline": (24, 1100)}
        if p.history:
            for kind, samples in self.recent.items():
                if samples:
                    predicted[kind] = tuple(mean(values) for values in zip(*samples))

        def age(j):
            return 1000 * (now - j.at)

        def margin(j):
            return (j.due - now) * 1000 - predicted[j.kind][1]

        def urgent(j):
            return age(j) >= p.age_ms or margin(j) <= p.wait_ms + 25

        def fast(j):
            return predicted[j.kind][0] <= 6

        def order(j):
            if urgent(j):
                return (0, min(j.due, j.at + p.age_ms / 1000), j.at)
            return (1, (p.quick * predicted[j.kind][1] / 4) - age(j), j.at)

        first = min(available, key=order)
        # Stop waiting when a fast class can run, on deadline pressure, or at quorum.
        similar = [j for j in available if fast(j) == fast(first)]
        if (
            not urgent(first)
            and not fast(first)
            and len(similar) < min(p.size, p.quorum)
            and age(first) < p.wait_ms
            and not any(fast(j) for j in available)
        ):
            return []
        batch = [first]
        high = first.count
        for j in sorted(
            (j for j in available if j is not first),
            key=lambda j: (fast(first) != fast(j), abs(first.count - j.count), order(j)),
        ):
            if len(batch) >= p.size:
                break
            if fast(first) != fast(j) and (
                not p.blend or fast(first) or (p.blend == 1 and not urgent(j))
            ):
                continue
            h = max(high, j.count)
            if (h + self.reserve) * (len(batch) + 1) > p.tokens:
                continue
            batch.append(j)
            high = h
        self.decisions.append(
            dict(
                queue=len(available),
                kinds=[j.kind for j in batch],
                ids=[j.rid for j in batch],
                urgent=urgent(first),
                oldest_ms=max(map(age, available)),
                estimates=predicted,
                padded=(high + self.reserve) * len(batch),
            )
        )
        return batch


def create_queue(engine, policy):
    return DecodeQueue(engine, policy) if policy.decode else Dispatcher(engine, policy)
