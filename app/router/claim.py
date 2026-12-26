"""Authenticated free voucher workflow under the original FastAPI application."""

from typing import Literal
from fastapi import APIRouter, Request, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.db.init_db import engine
from app.service import claims, offer_policy
from app.service.claim_model import intent
from app.controller.voucher import VoucherController

router = APIRouter(
    tags=["限量券"],
    responses={
        401: {"description": "请登录"},
        403: {"description": "签名不匹配"},
        404: {"description": "无本人订单"},
        409: {"description": "库存、活动、门店、价格或规则已变更"},
        410: {"description": "凭证超过120秒"},
        429: {"description": "队列已满"},
        503: {"description": "服务暂不可用"},
    },
)


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=256)


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(min_length=1, max_length=200)
    decision: Literal["confirm"]


@router.post("/ask")
async def ask(body: Ask, request: Request):
    import re
    from app.service import inference, advisor
    from app.service.discounts import Query

    uid = int(request.state.user["id"])
    if re.search(
        "附近|多少钱|预算|叠加|组合|周末|能否|为什么|试算|规则|我的券|已领|持券|条款", body.text
    ):
        return await advisor.decide(uid, request.state.redis, Query(text=body.text))
    if inference.configured():
        try:
            plan = await inference.plan(uid, body.text, request)
        except HTTPException as exc:
            if exc.status_code == 499:
                raise
            return {"action": "clarify", "hint": "模型繁忙，请用券号查券或手动预览"}
    else:
        plan = await intent(body.text)
    if plan.action == "list":
        return await VoucherController.queryVoucherOfShop(plan.id)
    if plan.action == "preview":
        return await claims.preview(int(request.state.user["id"]), plan.id)
    return {"action": "clarify", "hint": "请输入店铺编号或要预览的券号"}


@router.get("/preview/{vid}")
async def preview(request: Request, vid: int = Path(gt=0, le=2**63 - 1)):
    return await claims.preview(int(request.state.user["id"]), vid)


@router.post("/confirm")
async def confirm(body: Confirm, request: Request):
    return await claims.confirm(int(request.state.user["id"]), body.ticket, request.state.redis)


@router.get("/mine")
async def mine(request: Request):
    async with engine.connect() as db:
        rows = (
            (
                await db.execute(
                    text(
                        """SELECT o.id,o.voucher_id,v.title,o.created_at,
            o.used_at,c.ends_at,s.version AS policy_version FROM tb_claim_order o JOIN tb_voucher v ON o.voucher_id=v.id
            JOIN tb_claim_campaign c ON c.voucher_id=o.voucher_id
            LEFT JOIN tb_claim_snapshot s ON s.order_id=o.id
            WHERE o.user_id=:uid ORDER BY o.created_at DESC,o.id DESC LIMIT 100"""
                    ),
                    {"uid": int(request.state.user["id"])},
                )
            )
            .mappings()
            .all()
        )
    return [dict(r) for r in rows]


@router.post("/use/{order_id}")
async def use(request: Request, order_id: str = Path(pattern="^[0-9a-f]{32}$")):
    # Local self-use only. No merchant payment or settlement.
    p = {"uid": int(request.state.user["id"]), "oid": order_id}
    async with engine.begin() as db:
        await offer_policy.check_use(db, p["uid"], order_id)
        result = await db.execute(
            text(
                """UPDATE tb_claim_order o
            JOIN tb_claim_campaign c ON c.voucher_id=o.voucher_id
            JOIN tb_voucher v ON v.id=o.voucher_id
            SET o.used_at=UTC_TIMESTAMP() WHERE o.id=:oid AND o.user_id=:uid
            AND o.used_at IS NULL AND c.ends_at>UTC_TIMESTAMP() AND v.status=1 AND v.is_deleted=0"""
            ),
            p,
        )
        if not result.rowcount:
            used = (
                await db.execute(
                    text(
                        """SELECT used_at FROM tb_claim_order
                    WHERE id=:oid AND user_id=:uid"""
                    ),
                    p,
                )
            ).first()
            if not used:
                raise HTTPException(404, "订单不存在")
            if not used.used_at:
                raise HTTPException(409, "已过期或下架")
    return {"order": order_id, "used": True, "changed": bool(result.rowcount)}
