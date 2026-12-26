"""Per shop/version BM25 with optional bounded query-time link activation."""

import math, re, time
from collections import Counter


def terms(s):
    return re.findall(r"[a-z]+\d+|\d+", s.lower()) + re.findall(r"(?=([\u3400-\u9fff]{2}))", s)


def evidence(q, rows, mode="auto"):
    start = time.perf_counter()
    docs = {r["fragment"]: r for r in rows}
    direct = next((r for r in rows if r["source"] == "条款"), None)
    trace = []
    path = mode
    if mode == "auto":
        path = (
            "sql"
            if direct and (not direct["reference"] or direct["reference"] in docs)
            else "multi"
        )
    found = []
    if path == "sql":
        while direct and direct["fragment"] not in found and len(found) < 4:
            found.append(direct["fragment"])
            trace.append(dict(ids=[found[-1]], via="reference"))
            direct = docs.get(direct["reference"])
    else:
        counts = {cid: Counter(terms(d["body"])) for cid, d in docs.items()}
        df = Counter(k for c in counts.values() for k in c)
        avg = sum(sum(c.values()) for c in counts.values()) / max(1, len(counts))
        clues = set(terms(q))
        for hop in range(3 if path == "multi" else 1):
            score = {}
            for cid, c in counts.items():
                if cid in found:
                    continue
                relevance = sum(
                    math.log(1 + (len(counts) - df[t] + 0.5) / (df[t] + 0.5))
                    * 2.2
                    * c[t]
                    / (c[t] + 1.2 * (0.25 + 0.75 * sum(c.values()) / max(1, avg)))
                    for t in clues & set(c)
                )
                if relevance <= 0:
                    continue
                if path in ("context", "multi"):
                    relevance += (
                        docs[cid]["authority"] * 0.01 + int(docs[cid]["source"] == "条款") * 0.6
                    )
                    if any(docs[f]["reference"] == cid for f in found):
                        relevance += 2.0
                score[cid] = relevance
            pick = sorted(score, key=lambda k: -score[k])[: 1 if path == "multi" else 3]
            if not pick:
                break
            trace.append(dict(ids=pick, via=sorted(clues) if hop else ["query"]))
            found += pick
            clues = {
                w
                for cid in pick
                for w in re.findall(r"[a-z]+\d+", docs[cid]["body"].lower())
                if df[w] >= 2
            }
            if not clues:
                break
    return dict(
        citations=[docs[x] for x in found],
        rounds=trace,
        channel=path,
        ms=(time.perf_counter() - start) * 1000,
    )
