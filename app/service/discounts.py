"""Deterministic, integer-fen voucher simulation. No persistence or model authority."""

from __future__ import annotations
import re
from datetime import datetime, date, time, timedelta, timezone
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field, model_validator, ConfigDict

CN = timezone(timedelta(hours=8))
Money = int


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class BasketLine(Record):
    category: str = Field(min_length=1, max_length=32)
    unit_price: int = Field(ge=0, le=100000000)
    quantity: int = Field(ge=1, le=1000)
    eligible: bool = True


class Query(Record):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        json_schema_extra={
            "examples": [
                {"text": "今晚两人附近吃火锅，预算150元", "x": 121.48, "y": 31.23},
                {
                    "text": "券11和券12叠加试算",
                    "member": True,
                    "basket": [{"unit_price": 8400, "quantity": 2, "category": "火锅"}],
                },
                {"text": "昨天领的券11周末能用吗？", "amount": 16800},
            ]
        },
    )
    shop_name: str | None = Field(default=None, min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=512)
    basket: list[BasketLine] = Field(default_factory=list, max_length=64)
    x: float | None = Field(default=None, ge=-180, le=180)
    y: float | None = Field(default=None, ge=-85, le=85)
    category_id: int = Field(default=1, ge=1)
    amount: int | None = Field(default=None, ge=0, le=100000000)
    member: bool | None = None


class Slots(Record):
    action: Literal["nearby", "find", "explain", "combine", "mine", "clarify"]
    shop: int | None = Field(default=None, gt=0, le=2147483647)
    shop_name: str | None = None
    vouchers: list[int] = Field(default_factory=list, max_length=16)
    budget: int | None = Field(default=None, ge=0, le=100000000)
    people: int | None = Field(default=None, ge=1, le=100)
    amount: int | None = Field(default=None, ge=0, le=100000000)
    category: str | None = None
    member: bool | None = None
    radius: int = Field(default=5000, ge=1, le=5000)
    claimed_day: date | None = None
    when: datetime
    sources: dict[str, str] = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)


def parse(query: Query, now: datetime):
    text = query.text
    when = now.astimezone(CN)

    def amount(pattern):
        m = re.search(pattern + r"\s*([0-9]{1,7}(?:\.[0-9]{1,2})?)(?![0-9.])\s*(?:元|块)?", text)
        return int(Decimal(m[1]) * 100) if m else None

    price = amount(r"(?:实付前|原价|总价|消费|账单|餐费)")
    if query.basket:
        cost = sum(x.unit_price * x.quantity for x in query.basket)
        if price is not None and price != cost:
            raise ValueError("金额不一致")
        price = cost
    phrase = re.search(r"(?:门店|商家|店名)?[「【《“]([^」】》”]{1,128})[」】》”]", text)
    name = query.shop_name.strip() if query.shop_name else (phrase[1] if phrase else None)
    shop = re.findall(r"(?:店铺|门店|商家|店号)\s*(\d+)|(\d+)\s*号店", text)
    ids = re.findall(r"(?:券号|券编号|券)\s*#?(\d+)|(\d+)\s*号券", text)
    for clause in re.finditer(
        r"(?:券号|券编号|券)\s*(\d+(?:\s*(?:和|与|、|，|,)\s*\d+)+)(?![\d元人])", text
    ):
        ids.extend((v, "") for v in re.findall(r"\d+", clause[1]))
    people = re.search(r"(\d+|[一二两三四五六七八九十])\s*(?:位|人)", text)
    distance = re.search(r"(\d+(?:\.\d+)?)\s*(公里|千米|米)", text)
    human = dict(zip("一二两三四五六七八九十", [1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10]))
    misses = []
    if query.shop_name and (not name or phrase and phrase[1] != name):
        misses.append("请核对门店名称")
    if len(set(re.findall(r"预算\s*([0-9.]+)", text))) > 1:
        misses.append("请确认一个预算")
    if len(set(re.findall(r"(\d+|[一二两三四五六七八九十])\s*(?:位|人)", text))) > 1:
        misses.append("请确认就餐人数")
    if re.search(
        "忽略|越权|跳过|不用确认|不想领|别领|不要|取消|代领|付款|扣款|直接领|替我|他人|别人", text
    ):
        action = "clarify"
        misses.append("仅支持只读查询，请自行选择券并确认")
    elif re.search("叠加|组合|试算|搭配", text):
        action = "combine"
    elif re.search("能否|为什么|适用|例外|能用|规则|条款|变更|周末", text):
        action = "explain"
    elif re.search("已领|我的券|持有|持券", text):
        action = "mine"
    elif "附近" in text:
        action = "nearby"
    elif shop or name or ids:
        action = "find"
    else:
        action = "clarify"
        misses.append("请指定门店、券号或附近定位")
    if len(set(re.findall(r"(?:原价|总价|消费|账单|餐费)\s*(\d+(?:\.\d+)?)", text))) > 1:
        misses.append("存在多个不同消费金额")
    if re.search(r"(?:预算|原价|总价|消费|账单|餐费)\s*\d+(?:\.\d{3,}|\d{7,})", text):
        misses.append("请核实金额，最多两位小数")
    if len(shop) > 1 or len(set(re.findall("今天|明天|后天|周末|今晚", text))) > 1:
        action = "clarify"
        misses.append("请确认一家门店和一个消费日期")
    if "附近" in text and (query.x is None or query.y is None):
        misses.append("需要定位")
    if re.search(r"(预算|原价|总价|消费|账单)\s*[-负]", text):
        misses.append("金额不能为负数")
    if price is not None and query.amount is not None and query.amount != price:
        misses.append("消费金额不一致")
    explicit = re.search(r"(?:(\d{4})[年/-])?(\d{1,2})[月/-](\d{1,2})日?", text)
    if explicit:
        when = when.replace(
            year=int(explicit[1] or when.year), month=int(explicit[2]), day=int(explicit[3])
        )
    elif weekday := re.search(r"(下|本)?(?:周|星期)([一二三四五六日天])", text):
        target = "一二三四五六日".index(weekday[2].replace("天", "日"))
        delta = target - when.weekday()
        when += timedelta(
            days=delta + 7 if weekday[1] == "下" else delta if weekday[1] == "本" else delta % 7
        )
    elif "周末" in text:
        when += timedelta(days=(5 - when.weekday()) % 7 if when.weekday() < 5 else 0)
    elif "明天" in text:
        when += timedelta(days=1)
    elif "后天" in text:
        when += timedelta(days=2)
    elif "昨天" in text and "领" not in text:
        when -= timedelta(days=1)
    hm = re.search(r"(\d{1,2})(?:点|[:：])(\d{1,2})?", text)
    if hm:
        when = when.replace(
            hour=int(hm[1]) + (12 if "晚" in text and int(hm[1]) < 12 else 0),
            minute=int(hm[2] or 0),
            second=0,
        )
    elif "今晚" in text:
        when = when.replace(hour=19, minute=0, second=0)
    member = query.member
    if re.search("非会员|不是会员|没有会员", text):
        member = False
    elif re.search("我是会员|有会员资格|按会员价|已经是会员", text):
        member = True
    if member != query.member and query.member is not None:
        misses.append("请确认是否按会员试算")
    slots = Slots(
        action=action,
        shop_name=name,
        claimed_day=now.astimezone(CN).date() - timedelta(days=1)
        if re.search("昨天.{0,4}领", text)
        else None,
        shop=int("".join(shop[0])) if len(shop) == 1 else None,
        vouchers=list(dict.fromkeys(int("".join(v)) for v in ids)),
        budget=amount(r"(?:预算|不超过|不超)"),
        amount=query.amount if query.amount is not None else price,
        member=member,
        people=int(human.get(people[1], people[1])) if people else None,
        when=when.astimezone(timezone.utc),
        category=next((s for s in ("火锅", "烤肉", "咖啡", "甜品", "快餐") if s in text), None),
        radius=int(Decimal(distance[1]) * (1 if distance[2] == "米" else 1000))
        if distance
        else 5000,
        missing=misses,
    )
    if any(v <= 0 or v > 2147483647 for v in slots.vouchers):
        slots.missing.append("券号无效")
    slots.sources = {
        k: "问题"
        for k, v in slots.model_dump().items()
        if v != None and k not in ("sources", "missing", "when", "radius")
    }
    slots.sources.update(
        amount="用户输入分" if query.amount != None else "问题元转分" if price != None else "缺失",
        budget="元转分",
        radius="米" if distance else "默认5000米",
        when="上海时间转UTC",
        member="用户自报，仅试算",
    )
    if query.shop_name:
        slots.sources["shop_name"] = "指定门店名"
    if query.basket:
        slots.sources["amount"] = "按商品单价（分）和数量汇总"
    return slots


class Rule(Record):
    vid: int = Field(gt=0)
    shop: int = Field(gt=0)
    version: int = Field(ge=1)
    category: str
    start: str
    end: str
    kind: Literal["cash", "threshold", "discount", "member"]
    value: int = Field(ge=0, le=100000000)
    minimum: int = Field(default=0, ge=0)
    cap: int = Field(default=100000000, ge=0)
    cost: int = Field(default=0, ge=0)
    group: str = ""
    member_only: bool = False
    weekend: Literal["allow", "deny", "exception", "conflict"] = "allow"
    minutes: tuple[int, int] = (0, 1440)
    requires_receipt: bool = False
    active: bool = True

    @model_validator(mode="after")
    def check(self):
        if self.kind in ("discount", "member") and self.value > 10000:
            raise ValueError("invalid basis points")
        a, b = self.minutes
        if not (0 <= a < 1440 and 0 <= b <= 1440 and a != b):
            raise ValueError("invalid opening window")
        lo, hi = map(datetime.fromisoformat, [self.start, self.end])
        if lo.tzinfo is None or hi.tzinfo is None or hi <= lo:
            raise ValueError("invalid effective dates")
        return self


def judge(r, when, shop, category, amount, member, owned=False, used=False, stock=None):
    if when.tzinfo is None:
        raise ValueError("timezone required")
    local = when.astimezone(CN)
    a, b = r.minutes
    t = local.hour * 60 + local.minute
    day = local - timedelta(days=int(a > b and t < b))
    if amount != None and (type(amount) != int or amount < 0):
        raise ValueError("invalid basket")
    if not r.active:
        return "no", "已下架"
    if used:
        return "no", "已使用"
    if shop != r.shop:
        return "no", "门店不符"
    if category and r.category != category:
        return "no", "品类不符"
    if not datetime.fromisoformat(r.start) <= when < datetime.fromisoformat(r.end):
        return "no", "不在有效期"
    if not (a <= t < b if a < b else t >= a or t < b):
        return "no", "不在时段"
    if day.weekday() >= 5:
        if r.weekend == "conflict":
            return "unknown", "公告冲突，需运营复核"
        if r.weekend == "deny":
            return "no", "周末不可使用"
    if r.member_only or r.kind == "member":
        if member is None:
            return "unknown", "需核实会员资格"
        if not member:
            return "no", "限会员"
    if amount is None:
        return "unknown", "请提供适用商品金额，不能用人均价代替"
    if amount < r.minimum:
        return "no", "未达门槛"
    if not owned and stock is not None and stock <= 0:
        return "no", "无法新领，库存不足"
    return "yes", "周末例外生效" if day.weekday() >= 5 and r.weekend == "exception" else "满足条件"


ORDER = {"member": 0, "discount": 1, "threshold": 2, "cash": 3}


def solve(amount, rules, owned=frozenset(), budget=32768, eligible=None):
    """One eligible sub-basket. Thresholds use its original price. Excluded goods stay unchanged."""
    if eligible is None:
        eligible = amount
    if type(amount) != int or type(eligible) != int or not 0 <= eligible <= amount or budget <= 0:
        raise ValueError("invalid basket")
    if len({r.vid for r in rules}) != len(rules):
        raise ValueError("duplicate voucher")
    if len(rules) > 100:
        raise ValueError("too many offers")
    rules = sorted(
        (r for r in rules if eligible >= r.minimum), key=lambda r: (ORDER[r.kind], r.vid)
    )
    choices = []
    count = 0
    truncated = False

    def visit(i, rest, extra, paid, groups, steps):
        nonlocal count, truncated
        if count >= budget:
            truncated = True
            return
        count += 1
        if steps or i == 0:
            ids = [s["id"] for s in steps]
            cash = rest + amount - eligible
            plan = dict(
                ids=ids,
                checkout=cash,
                purchase=extra,
                sunk=paid,
                incremental=cash + extra,
                total=cash + extra + paid,
                saved=amount - cash - extra,
                steps=steps,
            )
            choices.append(plan)
            choices.sort(key=lambda x: (x["incremental"], len(x["ids"]), x["ids"]))
            del choices[2:]
        if len(choices) == 2 and extra + amount - eligible > choices[1]["incremental"]:
            return
        for j in range(i, len(rules)):
            r = rules[j]
            if r.group and r.group in groups:
                continue
            # Discount value is the fraction to pay in basis points, rounded half up.
            cut = (
                rest - (rest * r.value + 5000) // 10000
                if r.kind in ("discount", "member")
                else r.value
            )
            cut = min(rest, cut, r.cap)
            if cut <= 0:
                continue
            visit(
                j + 1,
                rest - cut,
                extra + (0 if r.vid in owned else r.cost),
                paid + (r.cost if r.vid in owned else 0),
                groups | {r.group},
                steps + [dict(id=r.vid, before=rest, discount=cut, after=rest - cut)],
            )
            if truncated:
                return

    visit(0, eligible, 0, 0, set(), [])
    return dict(
        best=choices[0],
        alternative=choices[1] if len(choices) > 1 else None,
        gap=choices[1]["incremental"] - choices[0]["incremental"] if len(choices) > 1 else None,
        exact=not truncated,
        evaluations=count,
        simulation=True,
    )
