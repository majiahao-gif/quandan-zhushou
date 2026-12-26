"""Authoritative filtering before reading clauses. No side effects on stock or wallets."""

from datetime import datetime, timezone, timedelta
from uuid import uuid4
import re
from sqlalchemy import text
from fastapi import HTTPException
from app.db.init_db import engine
from app.service.redis_service.shop_cache import nearby
from app.service.discounts import CN, Query, parse, judge, solve
from app.service.offer_policy import rule, decode, DecisionLog, authority
from app.service.offer_search import evidence


async def decide(uid, redis, q: Query):
    now = datetime.now(timezone.utc)
    try:
        s = parse(q, now)
    except (ValueError, OverflowError):
        raise HTTPException(422, "请核对人数、日期、距离和金额") from None
    if s.missing:
        return dict(action="clarify", missing=s.missing, shops=[])
    distances = {}
    if "附近" in q.text or s.action == "nearby":
        shops = await nearby(redis, q.category_id, q.x, q.y, 0, 80)
        distances = {int(r["id"]): int(r["distance"]) for r in shops if r["distance"] <= s.radius}
        if not distances:
            return dict(action="clarify", missing=["范围内没有符合条件的门店"], shops=[])
    params = {"uid": uid, "at": s.when.replace(tzinfo=None)}
    where = ["v.is_deleted=0", "b.is_deleted=0"]

    def clause(name, col, ids):
        binds = []
        for i, num in enumerate(ids):
            key = f"{name}{i}"
            binds.append(":" + key)
            params[key] = num
        where.append(col + " IN (" + ",".join(binds) + ")")

    if distances:
        clause("geo", "v.shop_id", distances)
    if s.shop:
        clause("sid", "v.shop_id", [s.shop])
    if s.shop_name:
        params["merchant"] = s.shop_name
        where.append("b.name=:merchant")
    if s.vouchers:
        clause("vid", "v.id", s.vouchers)
        if s.action == "combine" and (s.member is not None or "会员" in q.text):
            named = where[-1]
            placeholders = ",".join(":vid" + str(i) for i in range(len(s.vouchers)))
            where[-1] = f"""({named} OR (JSON_UNQUOTE(JSON_EXTRACT(p.rule,'$.kind'))='member'
                AND v.shop_id IN (SELECT shop_id FROM tb_voucher WHERE id IN ({placeholders}) AND is_deleted=0)))"""
    if s.claimed_day:
        start = (
            datetime.combine(s.claimed_day, datetime.min.time(), tzinfo=CN)
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )
        params.update(start=start, end=start + timedelta(days=1))
        where.append("o.created_at>=:start AND o.created_at<:end")
    if s.action == "mine" or re.search("昨天领|我的|已领|持有|领过", q.text):
        where.append("o.id IS NOT NULL")
    if not (distances or s.shop or s.shop_name or s.vouchers or "o.id IS NOT NULL" in where):
        return dict(action="clarify", missing=["需要门店、券号或本人持券范围"], shops=[])
    sql = (
        """SELECT v.id,v.title,v.shop_id,v.actual_value,v.pay_value,b.name,
        v.status,c.stock,c.starts_at,c.ends_at,o.id AS oid,o.used_at,o.created_at,ss.payload,
        p.rule,p.price,p.servings,p.version
        FROM tb_voucher v JOIN tb_shop b ON v.shop_id=b.id
        LEFT JOIN tb_claim_campaign c ON c.voucher_id=v.id
        LEFT JOIN tb_claim_order o ON o.user_id=:uid AND o.voucher_id=v.id
        LEFT JOIN tb_claim_snapshot ss ON ss.order_id=o.id
        LEFT JOIN tb_offer_version p ON p.voucher_id=v.id AND p.shop_id=v.shop_id
        AND p.version=(SELECT MAX(p2.version) FROM tb_offer_version p2 WHERE p2.voucher_id=v.id)
        WHERE """
        + " AND ".join(where)
        + " ORDER BY v.shop_id,v.id LIMIT 101"
    )
    shops = {}
    missing = []
    audit = uuid4().hex
    async with engine.begin() as db:
        rows = (await db.execute(text(sql), params)).mappings().all()
        if len(rows) > 100:
            return dict(action="clarify", missing=["请缩小门店或券号范围"], shops=[])
        if s.shop_name and len({r.shop_id for r in rows}) > 1:
            choices = [f"{i}号店" for i in sorted({r.shop_id for r in rows})]
            return dict(
                action="clarify",
                missing=["同名门店，请选择具体编号：" + "、".join(choices)],
                shops=[],
            )
        for row in rows:
            sid = row.shop_id
            hist = decode(row.payload) if row.oid and row.payload else None
            payload = hist.get("rule") if hist else None if row.oid else row.rule
            r = rule(payload) if payload else None
            if r and s.category and r.category != s.category:
                continue
            group = shops.setdefault(
                sid,
                dict(
                    shop=sid,
                    name=row.name,
                    distance=distances.get(sid),
                    offers=[],
                    rules=[],
                    owned=set(),
                    prices=set(),
                ),
            )
            if not r:
                missing.append(row.title + "：历史或当前规则待核实")
                group["offers"].append(
                    dict(
                        vid=row.id,
                        title=row.title,
                        status="unknown",
                        reason="历史或当前规则待核实",
                        claimable=False,
                        citations=[],
                    )
                )
                continue
            if (r.shop, r.vid, r.version) != (
                sid,
                row.id,
                hist["version"] if hist else row.version,
            ):
                raise HTTPException(409, "条款与门店或版本不符")
            offer = hist if hist else row
            if offer["price"] != None and (not offer["servings"] or offer["servings"] == s.people):
                group["prices"].add(offer["price"])
            docs = (
                (
                    await db.execute(
                        text("""SELECT voucher_id,version,fragment,shop_id,source,body,authority,
                    reference,effective,expires FROM tb_offer_clause
                    WHERE shop_id=:shop AND voucher_id=:v AND version=:version AND effective<=:at AND expires>:at
                    ORDER BY fragment"""),
                        dict(shop=sid, v=row.id, version=r.version, at=params["at"]),
                    )
                )
                .mappings()
                .all()
            )
            if hist and hist.get("clauses"):
                docs = [
                    x
                    for x in hist["clauses"]
                    if datetime.fromisoformat(x["effective"])
                    <= params["at"]
                    < datetime.fromisoformat(x["expires"])
                ]
            problem = authority(docs, r)
            if (
                r.kind in ("cash", "threshold") and r.value != row.actual_value
            ) or r.cost != row.pay_value:
                problem = "券面信息与规则冲突，待核实"
            if not row.starts_at and r.kind != "member" and not row.oid:
                problem = "发行渠道和库存待核实"
            proof = evidence(q.text, [dict(d) for d in docs if d["authority"] > 0])
            owned = bool(row.oid)
            if owned:
                group["owned"].add(r.vid)
            active = bool(
                row.status == 1
                and row.starts_at
                and row.starts_at <= now.replace(tzinfo=None) < row.ends_at
            )
            claimable = bool(
                not problem
                and active
                and not owned
                and row.stock
                and row.pay_value == 0
                and not r.member_only
                and r.weekend != "conflict"
                and r.active
                and r.kind != "member"
                and r.cost == 0
                and datetime.fromisoformat(r.start) <= now < datetime.fromisoformat(r.end)
            )
            group["offers"].append(
                dict(
                    vid=r.vid,
                    title=row.title,
                    version=r.version,
                    source="领取快照" if owned else "当前版本",
                    claimable=claimable,
                    owned=owned,
                    stock=row.stock,
                    used=bool(row.used_at),
                    active=row.status == 1,
                    campaign_end=row.ends_at,
                    starts_at=row.starts_at,
                    rule=r,
                    chain_error=problem,
                    **proof,
                )
            )
        for group in shops.values():
            prices = group.pop("prices")
            price = (
                s.amount if s.amount != None else next(iter(prices)) if len(prices) == 1 else None
            )
            group.update(
                amount=price,
                amount_source="用户试算"
                if s.amount != None
                else "已发布套餐价"
                if price != None
                else "待确认",
            )
            eligible = price
            if q.basket:
                valid_categories = {v["rule"].category for v in group["offers"] if "rule" in v}
                if len(valid_categories) > 1:
                    price = None
                    missing.append("跨品类商品需按适用范围分开试算")
                else:
                    eligible = sum(
                        x.unit_price * x.quantity
                        for x in q.basket
                        if x.eligible and x.category in valid_categories
                    )
            group["eligible_amount"] = eligible
            conflict = False
            for offer in group["offers"]:
                r = offer.pop("rule", None)
                if r is None:
                    continue
                state, why = judge(
                    r,
                    s.when,
                    group["shop"],
                    s.category,
                    eligible,
                    s.member,
                    offer["owned"],
                    offer["used"],
                    offer["stock"],
                )
                if not offer["active"]:
                    state, why = "no", "已下架"
                if (
                    offer["campaign_end"]
                    and not offer["starts_at"] <= params["at"] < offer["campaign_end"]
                ):
                    state, why = "no", "活动不在有效期"
                issue = offer.pop("chain_error")
                if issue and state != "no":
                    state, why = "unknown", issue
                    offer["claimable"] = False
                if state == "unknown":
                    missing.append(group["name"] + " · " + offer["title"] + "：" + why)
                    if "冲突" in why:
                        conflict = True
                offer.update(status=state, reason=why)
                if state == "yes":
                    group["rules"].append(r)
            rules = group.pop("rules")
            owned = group.pop("owned")
            if len(set(s.vouchers) - {v["vid"] for v in group["offers"]}) and s.action == "combine":
                missing.append("指定券不在同一门店，或有券号无法核实")
                conflict = True
            if price != None and rules and not conflict:
                result = solve(price, rules, owned, eligible=eligible)
                group["quote"] = result
                group["within_budget"] = (
                    result["best"]["incremental"] <= s.budget if s.budget != None else None
                )
            if conflict:
                group["review"] = True
                for item in group["offers"]:
                    item["claimable"] = False
        if not shops:
            missing.append("无可核实的门店、本人持券或活动")
        await db.execute(
            DecisionLog.__table__.insert().values(
                id=audit,
                owner=uid,
                action=s.action,
                evidence_count=sum(
                    len(r["citations"]) for g in shops.values() for r in g["offers"]
                ),
            )
        )
    return dict(
        id=audit,
        action=s.action,
        slots=s.model_dump(mode="json"),
        shops=sorted(
            shops.values(),
            key=lambda g: (
                g.get("within_budget") is False,
                g.get("quote", {}).get("best", {}).get("incremental", 10**10),
                g["shop"],
            ),
        ),
        missing=sorted(set(missing)),
        simulation=True,
    )
