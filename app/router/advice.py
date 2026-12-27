"""Logged-in, read-only decision endpoints. No model can issue a claim."""

import os
from typing import Literal
from uuid import UUID
from pathlib import Path
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from sqlalchemy import text
from app.db.init_db import engine
from app.service import advisor, inference
from app.service.discounts import Query

router = APIRouter(
    tags=["优惠决策"],
    responses={
        401: {"description": "请先登录或刷新会话"},
        404: {"description": "未找到本人记录"},
        409: {"description": "版本冲突或需要重新核实"},
        422: {"description": "位置、金额、日期或人数无效"},
        503: {"description": "依赖服务暂不可用"},
    },
)


@router.get("/assistant", response_class=HTMLResponse, summary="优惠试算与本人领券")
async def page():
    html = (Path(__file__).parent / "assistant.html").read_text("utf8")
    if os.getenv("VOUCHER_LAB") == "1":
        html = html.replace(
            "<!-- test-receiver -->", "<small>隔离演示请从本机测试接收端获取验证码。</small>"
        )
    return html


@router.get("/assistant/assets/{name}", include_in_schema=False)
async def asset(name: Literal["app.css", "app.js", "ui.js"]):
    return FileResponse(
        Path(__file__).parent / "assistant" / name,
        media_type="text/css" if name.endswith(".css") else "text/javascript",
    )


@router.post("/claim/decision", summary="只读试算，指定位置和金额，金额为分")
async def decide(q: Query, request: Request):
    return await advisor.decide(int(request.state.user["id"]), request.state.redis, q)


@router.post("/claim/explain", summary="核对条款，模型仅可在已查出的两条证据之间选择")
async def explain(q: Query, request: Request):
    uid = int(request.state.user["id"])
    result = await advisor.decide(uid, request.state.redis, q)
    offer = next(
        (
            v
            for g in result["shops"]
            if not g.get("review")
            for v in g["offers"]
            if len(v["citations"]) >= 2 and v["status"] != "unknown"
        ),
        None,
    )
    if not offer or not inference.configured():
        return result
    candidates = sorted(offer["citations"], key=lambda d: -d["authority"])
    expected = "例外授权" if any(word in q.text for word in ("例外", "周末", "授权")) else "条款"
    verified = next(
        (d for d in offer["citations"] if d["source"] == expected and d["authority"] > 0), None
    )
    if not verified:
        return result
    candidates = [d for d in candidates if d != verified][:1] + [verified]
    msg = q.text + "\nA. " + candidates[0]["body"][:350] + "\nB. " + candidates[1]["body"][:350]
    try:
        response = await inference.predict(uid, msg, "rule", request)
        key = response["output"].strip().strip("。.").upper()
        if key in ("A", "B") and candidates[int(key == "B")] == verified:
            result["suggested_fragment"] = verified["fragment"]
        else:
            result["degraded"] = "模型未能定位权威依据，以结构化条款为准"
        result["request_id"] = response["metrics"]["id"]
    except HTTPException as exc:
        if exc.status_code == 499:
            raise
        result["degraded"] = "只展示已核实条款"
    return result


@router.post("/claim/decision/{decision}/feedback")
async def feedback(decision: UUID, kind: Literal["terms", "amount", "missing"], request: Request):
    async with engine.begin() as db:
        row = await db.execute(
            text("UPDATE tb_offer_audit SET feedback=:kind WHERE owner=:uid AND id=:did"),
            dict(uid=int(request.state.user["id"]), kind=kind, did=decision.hex),
        )
        if not row.rowcount:
            raise HTTPException(404, "未找到本人试算")
    return {"pending": True}
