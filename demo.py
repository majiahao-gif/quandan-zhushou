"""Reproduce the dinner receipt in the README. No stock or order is modified."""

from datetime import datetime

from app.service.discounts import Rule, judge, solve


# The fixed timestamp makes this example independent of today's date.
AT = datetime.fromisoformat("2026-12-18T19:00:00+08:00")
PRICE = 16_800  # fen
COMMON = dict(
    shop=1,
    category="火锅",
    version=1,
    start="2026-01-01T00:00:00+08:00",
    end="2027-01-01T00:00:00+08:00",
)
RULES = [
    Rule(**COMMON, vid=11, kind="cash", value=2_500),
    Rule(**COMMON, vid=12, kind="threshold", minimum=16_000, value=2_000),
    Rule(**COMMON, vid=13, kind="member", value=9_000),  # 90% in basis points
]


def quote(member: bool, price: int = PRICE):
    eligible = [rule for rule in RULES if judge(rule, AT, 1, "火锅", price, member)[0] == "yes"]
    return solve(price, eligible)


if __name__ == "__main__":
    for member in (False, True):
        bill = quote(member)
        print("会员" if member else "普通顾客")
        for step in bill["best"]["steps"]:
            print(
                f'  规则 {step["id"]} · {step["before"] / 100:.2f}'
                f' − {step["discount"] / 100:.2f} = {step["after"] / 100:.2f} 元'
            )
        print(f'  新增支出 {bill["best"]["incremental"] / 100:.2f} 元')
        if bill["alternative"]:
            print(f'  备选方案 {bill["alternative"]["incremental"] / 100:.2f} 元')

    # An independent example with two mutually exclusive cash vouchers.
    exclusive = [
        Rule(**COMMON, vid=vid, kind="cash", value=value, group="dinner")
        for vid, value in [(21, 2_000), (22, 3_000)]
    ]
    best = solve(15_000, exclusive)["best"]
    print(f'互斥券 · 选用 {best["ids"]}，结账 {best["checkout"] / 100:.2f} 元')
