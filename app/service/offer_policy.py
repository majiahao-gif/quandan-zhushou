"""Version pinning and redemption guards for signed free claims; never calls a model."""

import hashlib, json
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import text
from app.service.discounts import Rule, judge
from app.models.mysql_model.decision import PolicyVersion, Clause, Snapshot, DecisionLog


def decode(value):
    return json.loads(value) if isinstance(value, str) else value


def rule(value):
    return Rule.model_validate_json(json.dumps(decode(value), ensure_ascii=False))


async def current(db, vid, lock=False):
    sql = """SELECT voucher_id,version,shop_id,rule,price,servings FROM tb_offer_version
        WHERE voucher_id=:vid ORDER BY version DESC LIMIT 1"""
    return (
        (await db.execute(text(sql + (" FOR UPDATE" if lock else "")), dict(vid=vid)))
        .mappings()
        .first()
    )


def authority(items, r):
    docs = {d["fragment"]: d for d in items if d["authority"] > 0}
    roots = [d for d in docs.values() if d["source"] == "条款"]
    if not roots:
        return "缺少生效条款"
    top = max(d["authority"] for d in roots)
    current = [d for d in roots if d["authority"] == top]
    if len(current) != 1:
        return "同级条款冲突"
    if r.weekend == "exception":
        notice = docs.get(current[0]["reference"])
        if not notice or notice["source"] != "门店公告":
            return "缺少适用公告"
        auth = docs.get(notice["reference"])
        if (
            not auth
            or auth["source"] != "例外授权"
            or auth["authority"] < max(top, notice["authority"], 30)
        ):
            return "例外缺少授权记录"
        if any(
            x["source"] == "例外授权" and x["authority"] == auth["authority"] and x != auth
            for x in docs.values()
        ):
            return "同级授权冲突"
    return None


async def validate_sources(db, r):
    items = (
        (
            await db.execute(
                text("""SELECT source, authority, fragment, reference, body, effective, expires,version,shop_id,voucher_id FROM tb_offer_clause
        WHERE shop_id=:sid AND voucher_id=:vid AND version=:rev
        AND effective<=UTC_TIMESTAMP() AND expires>UTC_TIMESTAMP() ORDER BY fragment FOR SHARE"""),
                dict(sid=r.shop, vid=r.vid, rev=r.version),
            )
        )
        .mappings()
        .all()
    )
    issue = authority(items, r)
    if issue:
        raise HTTPException(409, issue)
    return [dict(x) for x in items if x.authority > 0]


async def binding(db, vid, lock=False):
    core = (
        (
            await db.execute(
                text(
                    """SELECT v.shop_id,v.title,v.pay_value,v.actual_value,c.starts_at,c.ends_at
        FROM tb_voucher v JOIN tb_claim_campaign c ON c.voucher_id=v.id
        WHERE v.id=:vid AND v.status=1 AND v.is_deleted=0 AND v.type=1 AND v.pay_value=0
        AND c.starts_at<=UTC_TIMESTAMP() AND c.ends_at>UTC_TIMESTAMP()
        AND NOT EXISTS(SELECT 1 FROM tb_flash_sale f WHERE f.voucher_id=v.id)"""
                    + (" FOR UPDATE" if lock else "")
                ),
                dict(vid=vid),
            )
        )
        .mappings()
        .first()
    )
    if not core:
        raise HTTPException(409, "已下架、过期或库存通道冲突，请重新预览")
    rec = await current(db, vid, lock)
    data = dict(core)
    data.update(vid=vid, version=0)
    if rec:
        r = rule(rec.rule)
        if (
            (r.shop, r.vid, r.version) != (core.shop_id, vid, rec.version)
            or rec.shop_id != core.shop_id
            or r.cost != 0
            or r.kind == "member"
        ):
            raise HTTPException(409, "政策与活动不一致")
        if r.kind in ("cash", "threshold") and r.value != core.actual_value:
            raise HTTPException(409, "券面金额与条款不一致")
        now = datetime.now(timezone.utc)
        if not r.active or not datetime.fromisoformat(r.start) <= now < datetime.fromisoformat(
            r.end
        ):
            raise HTTPException(409, "活动政策未生效")
        if r.member_only or r.weekend == "conflict":
            raise HTTPException(409, "需运营核实资格或冲突公告")
        data["clauses"] = await validate_sources(db, r)
        data.update(
            version=r.version,
            rule=r.model_dump(mode="json"),
            price=rec.price,
            servings=rec.servings,
        )
    payload = json.dumps(data, default=str, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()[:32], data


async def check_quote(db, p):
    stamp, snap = await binding(db, p["vid"], True)
    if (
        (p.get("stamp") != stamp and (p.get("stamp") or snap["version"]))
        or snap["shop_id"] != p["shop"]
        or snap["actual_value"] != p["value"]
    ):
        raise HTTPException(409, "报价、价格或规则已变化，请重新预览")
    if datetime.now(timezone.utc).timestamp() >= p["deadline"]:
        raise HTTPException(410, "凭证过期，请重新预览")
    return snap


async def snapshot(db, oid, data):
    await db.execute(
        Snapshot.__table__.insert().values(
            order_id=oid, version=data["version"], payload=json.loads(json.dumps(data, default=str))
        )
    )


async def check_use(db, uid, oid):
    entry = (
        (
            await db.execute(
                text("""SELECT o.voucher_id,o.used_at,s.version,s.payload,v.shop_id,
        v.actual_value,v.pay_value FROM tb_claim_order o JOIN tb_voucher v ON o.voucher_id=v.id
        LEFT JOIN tb_claim_snapshot s ON s.order_id=o.id WHERE o.id=:oid AND o.user_id=:uid FOR UPDATE"""),
                dict(uid=uid, oid=oid),
            )
        )
        .mappings()
        .first()
    )
    if not entry:
        raise HTTPException(404, "订单不存在")
    if entry.used_at:
        return
    if not entry.version:
        if await current(db, entry.voucher_id):
            raise HTTPException(409, "历史条款缺失，须先核实")
        return
    data = decode(entry.payload)
    r = rule(data["rule"])
    if (
        r.vid != entry.voucher_id
        or r.version != entry.version
        or r.shop != entry.shop_id
        or data["actual_value"] != entry.actual_value
        or entry.pay_value != 0
    ):
        raise HTTPException(409, "门店或金额已变更，须复核")
    if r.requires_receipt or r.minimum or r.member_only or r.kind != "cash" or r.cap < r.value:
        raise HTTPException(409, "需要真实消费或会员凭证，试算不能核销")
    if data.get("clauses"):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        valid = [
            x
            for x in data["clauses"]
            if datetime.fromisoformat(x["effective"]) <= now < datetime.fromisoformat(x["expires"])
        ]
        issue = authority(valid, r)
        if issue:
            raise HTTPException(409, issue)
    else:
        await validate_sources(db, r)
    state, why = judge(
        r, datetime.now(timezone.utc), entry.shop_id, r.category, 0, None, owned=True
    )
    if state != "yes":
        raise HTTPException(409, why)
